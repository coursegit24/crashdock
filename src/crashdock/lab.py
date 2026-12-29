"""Test an AI model from the browser. Used only by `crashdock play`, on the user's own computer.

The API key lives in the client that talks to the provider, and nowhere else: it is never stored on the test, saved, logged or
sent back to the page. When the test ends, the client is closed and dropped.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from . import __version__, variants
from .agents import llm
from .channels import VARIANTS
from .guard import LOCAL
from .packs import PACKS, open_session, suite
from .report import summarise

OPENAI = "https://api.openai.com/v1"
KEY_NAMES = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
SIZES = {"quick": "Quick look", "seed": "One set", "full": "Full test"}
KEPT, STEPS, GIVE_UP = 5, 60, 5
TESTS: dict[str, Test] = {}
GATE = threading.Lock()


class Stopped(Exception):
    pass


class Outage(Exception):
    """The provider keeps failing. Its errors must not be scored as the model's mistakes."""


def jobs(pack: str, size: str) -> list[tuple[str, str, str]]:
    """Quick takes one case for each kind of trouble. Channels compares those same cases in every channel and language."""
    if pack == "channels":
        plain = jobs("release", "quick" if size == "quick" else "seed")
        return plain + [(f, t, f"{s}@{v}") for v in VARIANTS for f, t, s in plain]
    if pack not in PACKS or size not in SIZES:
        raise ValueError("Choose a use case and a size from the list")
    if size == "full":
        return [c for n in range(PACKS[pack]["seeds"]) for c in suite(n + 1, pack=pack)]
    if size == "seed":
        return suite(1, pack=pack)
    families = list(PACKS[pack]["families"])
    return [(families[n % len(families)], trap, "1") for n, trap in enumerate(PACKS[pack]["traps"])]


def options() -> dict:
    """What the page can offer. Says whether a key is already set on this computer, never what it is."""
    packs = {name: {"title": p["title"], "sizes": {s: len(jobs(name, s)) for s in SIZES}} for name, p in PACKS.items()}
    packs["channels"] = {
        "title": "Channels and languages (freight release)",
        "sizes": {s: len(jobs("channels", s)) for s in ("quick", "seed")},
    }
    return {"packs": packs, "sizes": SIZES, "key_ready": {k: bool(os.getenv(v)) for k, v in KEY_NAMES.items()}}


def connect(provider: str, key: str, address: str):
    """Returns the client for a provider. The only place that ever holds the key."""
    if provider == "anthropic":
        key = key or os.getenv("ANTHROPIC_API_KEY", "")
        if not key:
            raise ValueError("Enter an API key")
        try:
            from anthropic import Anthropic
        except ImportError:
            raise ValueError('Anthropic models need one more package. Run: pip install -e ".[anthropic]"') from None
        return Anthropic(api_key=key, timeout=120, max_retries=4)
    if provider not in ("openai", "compatible"):
        raise ValueError("Choose a provider from the list")
    if provider == "openai":
        address, key = OPENAI, key or os.getenv("OPENAI_API_KEY", "")
        if not key:
            raise ValueError("Enter an API key")
    url = urlsplit(address.strip())
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
        raise ValueError("Enter a full server address, for example http://localhost:8080/v1")
    host = f"[{url.hostname}]" if ":" in url.hostname else url.hostname
    if key and url.scheme == "http" and host not in LOCAL:
        raise ValueError("That address is not encrypted, so your key was not sent. Use an https address")
    # No redirects, so a server cannot pass the key on to another address.
    return httpx.Client(
        base_url=address.strip().rstrip("/") + "/",
        headers={"Authorization": f"Bearer {key}"} if key else {},
        timeout=600,
        follow_redirects=False,
        transport=httpx.HTTPTransport(retries=2),
    )


def explain(exc: Exception, key: str) -> str:
    """A provider error in plain words, with anything that looks like a key taken out."""
    reply = getattr(exc, "response", None)
    status = getattr(reply, "status_code", None)
    detail = ""
    if reply is not None:
        try:
            body = reply.json()
            detail = (
                body["error"]["message"]
                if isinstance(body.get("error"), dict)
                else str(body.get("error") or body.get("detail") or "")
            )
        except Exception:  # noqa: BLE001  the body is only a hint
            detail = ""
    known = {
        401: "The provider refused the API key.",
        403: "The provider refused this key or model.",
        404: "The provider does not know this model, or the address is wrong.",
        429: "The provider's rate or spending limit was reached.",
    }
    first = known.get(status) or (
        f"The provider answered with error {status}."
        if status
        else "Could not reach the server." if "Connect" in type(exc).__name__ else f"{type(exc).__name__}: {exc}"
    )
    text = f"{first} {detail}".strip()
    if key:
        text = text.replace(key, "[key]")
    return re.sub(r"\b(sk|key)-[\w*.\-]{4,}", "[key]", text)[:400]


class Test:
    def __init__(self, provider: str, model: str, pack: str, size: str, key: str, address: str, workers: int):
        self.id, self.model, self.pack, self.size = uuid.uuid4().hex, model, pack, size
        self.jobs, self.rows = jobs(pack, size), {}
        self.state, self.error, self.saved = "running", "", ""
        self.began, self.ended, self.streak = time.time(), 0.0, 0
        self.stop, self.lock = threading.Event(), threading.Lock()
        client = connect(provider, key, address)
        agent = llm.agent("anthropic" if provider == "anthropic" else "openai", model, client)
        threading.Thread(target=self._run, args=(agent, client, key, workers), daemon=True).start()

    # ---- work
    def _run(self, agent, client, key: str, workers: int) -> None:
        state = "stopped"
        try:
            # One case first. A wrong key or model name then costs one call, not a hundred failures.
            self._case(agent, 0, key, probe=True)
            with ThreadPoolExecutor(workers) as pool:
                list(pool.map(lambda n: self._case(agent, n, key), range(1, len(self.jobs))))
            state = "stopped" if self.stop.is_set() else "done"
        except Stopped:
            pass
        except Outage as exc:
            state, self.error = "failed", f"Stopped, because the provider failed {GIVE_UP} times in a row. {exc}"
        except Exception as exc:  # noqa: BLE001  shown on the page in plain words
            state, self.error = "failed", explain(exc, key)
        finally:
            client.close()
            self.ended = time.time()
            self.state = state  # last, so a finished test is complete when the page sees it

    def _case(self, agent, n: int, key: str, probe: bool = False) -> None:
        if self.stop.is_set():
            return
        session, usage, error = open_session(*self.jobs[n]), None, ""
        real = session.call

        def call(name, args=None):
            if self.stop.is_set():
                raise Stopped
            return real(name, args)

        session.call = call
        try:
            usage = agent(session)
        except Stopped:
            if probe:
                raise
            return
        except Exception as exc:  # noqa: BLE001  a crash fails its case, as in every other run
            if probe:
                raise
            error = explain(exc, key)
        row = session.grade(
            error=error, input_tokens=getattr(usage, "input_tokens", 0), output_tokens=getattr(usage, "output_tokens", 0)
        ).as_dict()
        steps = [{"tool": c["tool"], "args": c["args"]} for c in session.calls[:STEPS] if c]
        with self.lock:
            self.rows[n] = (row, steps)
            self.streak = self.streak + 1 if error else 0
            if self.streak >= GIVE_UP:
                self.stop.set()
                raise Outage(error)

    # ---- what the page sees
    def results(self) -> list[dict]:
        with self.lock:
            return [self.rows[n][0] for n in sorted(self.rows)]

    def progress(self) -> dict:
        with self.lock:
            rows = {n: r for n, (r, _) in self.rows.items()}
        cells = [
            {
                "n": n,
                "family": f,
                "trap": t,
                "variant": s.partition("@")[2],
                "state": (
                    "waiting"
                    if n not in rows
                    else "critical" if rows[n]["critical"] else "passed" if rows[n]["passed"] else "failed"
                ),
            }
            for n, (f, t, s) in enumerate(self.jobs)
        ]
        done = list(rows.values())
        errors = sum(bool(r["error"]) for r in done)
        fair = self.state == "done" and self.size == "full" and self.pack != "channels" and not errors
        return {
            "id": self.id,
            "model": self.model,
            "pack": self.pack,
            "size": self.size,
            "state": self.state,
            "error": self.error,
            "cells": cells,
            "total": len(self.jobs),
            "done": len(done),
            "passed": sum(r["passed"] for r in done),
            "critical": sum(bool(r["critical"]) for r in done),
            "errors": errors,
            "tokens": sum(r["input_tokens"] + r["output_tokens"] for r in done),
            "seconds": round((self.ended or time.time()) - self.began),
            "saved": self.saved,
            "can_save": fair and not self.saved,
        }

    def case(self, n: int) -> dict:
        with self.lock:
            if n not in self.rows:
                raise ValueError("That case has not finished")
            row, steps = self.rows[n]
        family, trap, seed = self.jobs[n]
        pack = PACKS["release" if self.pack == "channels" else self.pack]
        return {
            "family": family,
            "trap": trap,
            "seed": seed,
            "about": pack["traps"][trap],
            "passed": row["passed"],
            "critical": row["critical"],
            "failed_checks": [k for k, v in row["checks"].items() if v is False],
            "error": row["error"],
            "steps": steps,
        }

    def card(self) -> dict:
        """The scorecard. The same shape as `crashdock run` writes, so every other command can read it."""
        if self.state == "running":
            raise ValueError("The test is still running")
        rows = self.results()
        if not rows:
            raise ValueError("No case finished, so there is no scorecard")
        if self.pack == "channels":
            return self._channels()
        return {
            "agent": self.model,
            "pack": self.pack,
            "bench_version": __version__,
            "seeds": sorted({s for _, _, s in self.jobs}),
            "note": f"Run from the browser. {SIZES[self.size]}.",
            "finished_at": datetime.fromtimestamp(self.ended, UTC).isoformat(timespec="seconds"),
            "seconds": round(self.ended - self.began, 1),
            "summary": summarise(rows),
            "results": rows,
        }

    def _channels(self) -> dict:
        if len(self.rows) != len(self.jobs):
            raise ValueError("Channels can be compared only when every case has finished")
        rows: dict[str, list[dict]] = {}
        for (_, _, seed), row in zip(self.jobs, self.results(), strict=True):
            rows.setdefault(seed.partition("@")[2], []).append(row)
        return variants.card(self.model, "release", ["1"], rows)

    def save(self) -> str:
        if not self.progress()["can_save"]:
            raise ValueError("Only a finished full test with no provider errors can go on the scoreboard")
        folder = Path.cwd() / "results"
        folder.mkdir(exist_ok=True)
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", self.model).strip(".-") or "model"
        file = folder / f"{name}-{self.pack}.json"
        for n in range(2, 100):
            if not file.exists():
                break
            file = folder / f"{name}-{self.pack}-{n}.json"  # never replaces an earlier result
        file.write_text(json.dumps(self.card(), indent=1), encoding="utf-8")
        self.saved = f"results/{file.name}"
        return self.saved


def start(body: dict) -> Test:
    model = str(body.get("model") or "").strip()
    if not re.fullmatch(r"[\w .:/@+-]{1,80}", model):
        raise ValueError("Enter the model's name exactly as the provider writes it")
    workers = body.get("workers")
    workers = workers if workers in (1, 2, 4, 8) else 4
    with GATE:
        if any(t.state == "running" for t in TESTS.values()):
            raise ValueError("A test is already running. Stop it first, or wait for it to finish")
        test = Test(
            str(body.get("provider") or ""),
            model,
            str(body.get("pack") or ""),
            str(body.get("size") or ""),
            str(body.get("key") or "").strip(),
            str(body.get("address") or ""),
            workers,
        )
        TESTS[test.id] = test
        while len(TESTS) > KEPT:
            TESTS.pop(next(iter(TESTS)))
    return test


def find(test_id: str) -> Test:
    if test_id not in TESTS:
        raise ValueError("No such test. It may have ended when crashdock play was restarted")
    return TESTS[test_id]


def latest() -> dict | None:
    return next(reversed(TESTS.values())).progress() if TESTS else None
