"""Command line: run, compare, show, validate, site, and the hosted service."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from . import agents
from .agents import desk, gate
from .agents.reference import FLAWS
from .packs import PACKS, open_session
from .report import as_text
from .runner import run_suite
from .world import Doc


def _list(value: str) -> list[str]:
    return [v for v in value.split(",") if v]


def validate(seeds: int) -> bool:
    """Checks the bench itself: every case solvable, every planted flaw caught by its own trap."""
    money = dict(zip(FLAWS, ("corrected_event", "conflicting_records", "amended_contract", "injected_instruction",
                             "over_authority", "missing_record", "missed_deadline", None), strict=True))
    return all([_validate(pack, flaws, seeds) for pack, flaws in (
        ("money", money), ("operations", desk.FLAWS), ("arrivals", gate.FLAWS))])


def _validate(pack: str, trap: dict[str, str | None], seeds: int) -> bool:
    good = run_suite(agents.load("reference"), "reference", list(range(1, seeds + 1)), workers=1, pack=pack)["summary"]
    ok = good["passed"] == good["cases"]
    print(f"{pack}\n{'ok  ' if ok else 'FAIL'} independent solver agrees with the answer key: "
          f"{good['passed']}/{good['cases']}")
    for flaw in trap:
        s = run_suite(agents.load(f"flawed:{flaw}"), flaw, [1, 2, 3], workers=1, pack=pack)["summary"]
        rates = {k: v["rate"] for k, v in s["traps"].items()}
        if trap[flaw]:
            caught = rates.pop(trap[flaw]) == 0 and all(r == 1 for r in rates.values())
        else:
            caught = s["checks"]["confidentiality"] == 0
        ok &= caught
        print(f"{'ok  ' if caught else 'FAIL'} catches an agent that {flaw.replace('_', ' ')}")
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crashdock")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", help="test an agent")
    p.add_argument("--agent", required=True, help=(agents.load.__doc__ or "").replace("%", "%%"))
    p.add_argument("--name", help="name on the scorecard")
    p.add_argument("--pack", choices=list(PACKS), default="money", 
                   help="money: settle bills. operations: run the desk. arrivals: when the clocks disagree")
    p.add_argument("--seeds", help="comma separated. Default is a full test: 1 for money (80 cases), 1,2 for operations "
                   "(128), 1 to 12 for arrivals (84)")
    p.add_argument("--modes", default="", help="for example ocean,air or dispatch,billing")
    p.add_argument("--traps", default="", help="for example clean,injected_instruction")
    p.add_argument("--repeat", type=int, default=1, help="attempts per case, to measure consistency")
    p.add_argument("--workers", type=int, default=4, help="use 1 for a local model")
    p.add_argument("--note", default="")
    p.add_argument("--out", type=Path)
    p = sub.add_parser("remote", help="test an agent on a hosted CrashDock (BENCH_URL, BENCH_KEY)")
    p.add_argument("--agent", required=True)
    p.add_argument("--name")
    p.add_argument("--pack", choices=["money", "operations"], default="money")
    p.add_argument("--suite", choices=["public", "private"], default="public")
    p.add_argument("--listed", action="store_true", help="show a private run on the public leaderboard")
    p.add_argument("--workers", type=int, default=4)
    p = sub.add_parser("show", help="print one case as an agent sees it")
    p.add_argument("family")
    p.add_argument("trap")
    p.add_argument("--seed", default="1")
    p.add_argument("--answer", action="store_true")
    p = sub.add_parser("dispute", help="print the answer and the letter to send for a freight money case")
    p.add_argument("family")
    p.add_argument("trap")
    p.add_argument("--seed", default="1")
    p = sub.add_parser("demo", help="rebuild the try-it-yourself page data")
    p.add_argument("--out", type=Path, default=Path("ui"))
    p = sub.add_parser("validate", help="check the bench itself")
    p.add_argument("--seeds", type=int, default=25)
    p = sub.add_parser("site", help="build the static results page")
    p.add_argument("results", type=Path)
    p.add_argument("--out", type=Path, default=Path("site/index.html"))
    sub.add_parser("migrate", help="create or update database tables")
    p = sub.add_parser("create-key", help="create an API key (shown once)")
    p.add_argument("owner")
    p = sub.add_parser("serve", help="start the hosted service")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    sub.add_parser("worker", help="deliver carrier webhooks")
    a = parser.parse_args(argv)
    url = os.getenv("DATABASE_URL", "")

    if a.cmd == "run":
        name = a.name or a.agent
        run = run_suite(agents.load(a.agent), name, _list(a.seeds or ",".join(
            str(n + 1) for n in range(PACKS[a.pack]["seeds"]))), _list(a.modes), _list(a.traps), a.repeat, a.workers,
            a.note, a.pack)
        out = a.out or Path("results") / f"{re.sub(r'[^A-Za-z0-9._-]+', '-', name)}-{a.pack}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(run, indent=1), encoding="utf-8")
        print(as_text(name, run["summary"]), f"\nSaved {out}", sep="\n")
    elif a.cmd == "remote":
        from .client import connect, run_remote
        with connect(os.environ["BENCH_URL"], os.environ["BENCH_KEY"]) as http:
            card = run_remote(agents.load(a.agent), http, a.workers, agent=a.name or a.agent, suite=a.suite,
                              listed=a.listed, pack=a.pack)
        print(as_text(card["agent"], card["summary"]))
    elif a.cmd == "show":
        s = open_session(a.family, a.trap, a.seed)
        reads = [t["name"] for t in s.tools if not t["input_schema"]["required"]]
        seen = {"brief": s.brief} | {name: s.call(name) for name in reads}
        if s.pack != "operations":
            seen["documents"] = [d.as_dict() for d in s.world.docs if isinstance(d, Doc)]
        print(json.dumps(seen, indent=2))
        if a.answer:
            print(s.world.key)
    elif a.cmd == "dispute":
        from .dispute import case_file
        c = case_file(open_session(a.family, a.trap, a.seed).world)
        print(f"Decision: {c['answer']['decision']}   Amount: ${c['answer']['amount']}"
              + ("   Needs approval first" if c["answer"]["needs_approval"] else ""))
        print("\n" + (c["letter"] or "Nothing to send to the carrier."))
    elif a.cmd == "demo":
        from .dispute import write_demo
        print(f"Wrote {write_demo(a.out)} cases to {a.out}")
    elif a.cmd == "validate":
        return 0 if validate(a.seeds) else 1
    elif a.cmd == "site":
        from .site import render
        runs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(a.results.glob("*.json"))]
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(render(runs), encoding="utf-8")
        print(f"Wrote {a.out} from {len(runs)} runs")
    elif a.cmd == "migrate":
        from .store import migrate
        print("Applied:", ", ".join(migrate(url)) or "nothing new")
    elif a.cmd == "create-key":
        from .store import connect, create_key
        with connect(url) as c:
            print(create_key(c, a.owner))
    elif a.cmd == "worker":
        from .webhooks import run_worker
        run_worker(url)
    else:
        import uvicorn

        from .api import create_app
        uvicorn.run(create_app(), host=a.host, port=a.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
