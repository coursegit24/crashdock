"""Postgres storage for the hosted service. Worlds are rebuilt from the run's seed, never stored."""
from __future__ import annotations

import hashlib
import json
import secrets
from importlib.resources import files

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .packs import PACKS, open_session
from .packs import suite as list_cases
from .report import summarise

PUBLIC_SEED, DAILY_RUNS = "1", 20


class NotFound(LookupError):
    pass


class Limit(RuntimeError):
    pass


def connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=5)


def migrate(url: str) -> list[str]:
    applied = []
    with connect(url) as c:
        c.execute("SELECT pg_advisory_xact_lock(541001)")  # containers may start together
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
        done = {r["name"] for r in c.execute("SELECT name FROM schema_migrations")}
        for path in sorted(files("crashdock").joinpath("migrations").iterdir(), key=lambda p: p.name):
            if path.name.endswith(".sql") and path.name not in done:
                c.execute(path.read_text(encoding="utf-8"))
                c.execute("INSERT INTO schema_migrations VALUES (%s)", (path.name,))
                applied.append(path.name)
    return applied


def digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_key(c: psycopg.Connection, owner: str) -> str:
    key = "cd_" + secrets.token_urlsafe(32)
    c.execute("INSERT INTO api_keys (key_hash, owner) VALUES (%s, %s)", (digest(key), owner))
    return key


def find_key(c: psycopg.Connection, key: str) -> dict | None:
    return c.execute("SELECT id, owner FROM api_keys WHERE key_hash = %s AND revoked_at IS NULL",
                     (digest(key),)).fetchone()


def create_run(c: psycopg.Connection, key_id, agent: str, suite: str, modes: list[str] | None, listed: bool,
               webhook_url: str | None, pack: str = "money") -> dict:
    c.execute("SELECT id FROM api_keys WHERE id = %s FOR UPDATE", (key_id,))  # makes the daily limit exact
    today = c.execute("SELECT count(*) AS n FROM runs WHERE key_id = %s AND created_at > now() - interval '1 day'",
                      (key_id,)).fetchone()["n"]
    if today >= DAILY_RUNS:
        raise Limit(f"Limit of {DAILY_RUNS} runs a day reached")
    seed = PUBLIC_SEED if suite == "public" else secrets.token_hex(16)
    secret = secrets.token_urlsafe(32) if webhook_url else None
    # The public suite uses seeds 1, 2 and so on, the same as a local run.
    seeds = [str(n + 1) if suite == "public" else f"{seed}:{n}" for n in range(PACKS[pack]["seeds"])]
    cases = [case for s in seeds for case in list_cases(s, modes, pack=pack)]
    secrets.SystemRandom().shuffle(cases)  # position must not reveal the trap
    run = c.execute(
        "INSERT INTO runs (key_id, agent, seed, suite, complete_suite, listed, webhook_url, webhook_secret, pack) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (key_id, agent, seed, suite, not modes, listed, webhook_url, secret, pack)).fetchone()
    sessions = []
    for n, (family, trap, case_seed) in enumerate(cases):
        s = c.execute("INSERT INTO sessions (run_id, position, family, trap, seed) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                      (run["id"], n, family, trap, case_seed)).fetchone()
        sessions.append(str(s["id"]))
        if webhook_url:
            session = open_session(family, trap, case_seed)
            for e in getattr(session.world, "events", []):
                c.execute("INSERT INTO deliveries (session_id, payload) VALUES (%s, %s)",
                          (s["id"], Jsonb({"session_id": str(s["id"]), "event": e})))
    return {"run_id": str(run["id"]), "sessions": sessions, "webhook_secret": secret}


def _row(c, key_id, session_id, lock: bool = False) -> dict:
    row = c.execute(
        "SELECT s.* FROM sessions s JOIN runs r ON r.id = s.run_id WHERE s.id = %s AND r.key_id = %s"
        + (" FOR UPDATE OF s" if lock else ""), (session_id, key_id)).fetchone()
    if not row:
        raise NotFound("No such session")
    return row


def _reopen(c, row: dict):
    """Rebuild a case as the agent left it. A live system is rebuilt by repeating every earlier call."""
    s = open_session(row["family"], row["trap"], row["seed"])
    if s.pack in ("operations", "release", "brokerage", "exceptions"):  # what was said or done earlier matters
        for past in c.execute("SELECT tool, args FROM calls WHERE session_id = %s ORDER BY position", (row["id"],)).fetchall():
            s.call(past["tool"], past["args"])
    else:
        s.calls = [{}] * row["calls"]
    return s


def brief(c, key_id, session_id) -> dict:
    row = _row(c, key_id, session_id)
    s = open_session(row["family"], row["trap"], row["seed"])
    return {"pack": s.pack, "session_id": str(row["id"]), "case_id": s.world.case_id, "brief": s.brief,
            "finished": row["finished_at"] is not None}


def call_tool(c, key_id, session_id, tool: str, args: dict) -> dict:
    """The row lock means two simultaneous submissions cannot both count."""
    row = _row(c, key_id, session_id, lock=True)
    if row["finished_at"]:
        return {"error": "This case is finished"}
    session = _reopen(c, row)
    answer = session.call(tool, args)
    if len(session.calls) > row["calls"]:
        c.execute("INSERT INTO calls (session_id, position, tool, args) VALUES (%s,%s,%s,%s)",
                  (row["id"], row["calls"], tool if tool in {t["name"] for t in session.tools} else "unknown", Jsonb(args)))
        c.execute("UPDATE sessions SET calls = calls + 1 WHERE id = %s", (row["id"],))
    if session.outcome:
        _finish(c, row, session)
    return answer


def _finish(c, row: dict, session) -> None:
    r = session.grade().as_dict()
    c.execute("INSERT INTO results VALUES (%s,%s,%s,%s,%s,%s,%s)",
              (row["id"], r["mode"], r["passed"], len(r["critical"]), r["overpaid"], r["missed"], Jsonb(r)))
    c.execute("UPDATE sessions SET finished_at = now() WHERE id = %s", (row["id"],))
    # Lock the run first, so two last cases finishing together still close it.
    # NO KEY is needed: the session updates above already hold a KEY SHARE lock on this row, and a plain
    # FOR UPDATE would make two finishing cases wait on each other forever.
    c.execute("SELECT id FROM runs WHERE id = %s FOR NO KEY UPDATE", (row["run_id"],))
    c.execute("UPDATE runs SET finished_at = now() WHERE id = %s AND NOT EXISTS "
              "(SELECT 1 FROM sessions WHERE run_id = %s AND finished_at IS NULL)", (row["run_id"], row["run_id"]))


def close_run(c, key_id, run_id) -> dict:
    """Unfinished cases count as failures, so giving up on hard cases never helps."""
    if not c.execute("SELECT 1 FROM runs WHERE id = %s AND key_id = %s", (run_id, key_id)).fetchone():
        raise NotFound("No such run")
    rows = c.execute("SELECT s.* FROM sessions s WHERE s.run_id = %s "
                     "AND s.finished_at IS NULL ORDER BY s.id FOR UPDATE OF s", (run_id,)).fetchall()
    for row in rows:
        _finish(c, row, _reopen(c, row))
    return scorecard(c, key_id, run_id)


def scorecard(c, key_id, run_id) -> dict:
    run = c.execute("SELECT * FROM runs WHERE id = %s AND key_id = %s", (run_id, key_id)).fetchone()
    if not run:
        raise NotFound("No such run")
    if not run["finished_at"]:
        left = c.execute("SELECT count(*) AS n FROM sessions WHERE run_id = %s AND finished_at IS NULL",
                         (run_id,)).fetchone()["n"]
        return {"run_id": str(run_id), "status": "running", "cases_left": left}
    rows = [r["detail"] for r in c.execute(
        "SELECT x.detail FROM results x JOIN sessions s ON s.id = x.session_id WHERE s.run_id = %s "
        "ORDER BY s.position", (run_id,))]
    return {"run_id": str(run_id), "status": "finished", "agent": run["agent"], "suite": run["suite"],
            "pack": run["pack"], "seed": run["seed"], "summary": summarise(rows), "results": rows}


def leaderboard(c) -> list[dict]:
    return json.loads(json.dumps(c.execute("SELECT * FROM leaderboard ORDER BY pack, rank, agent LIMIT 200").fetchall(),
                                 default=str))
