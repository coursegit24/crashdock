"""Command line: run, compare, show, validate, site, play, and the hosted service."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from . import agents
from .agents import broker, desk, dock, gate, watch
from .agents.reference import FLAWS
from .packs import PACKS, catalog, check_case, open_session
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
        ("money", money), ("operations", desk.FLAWS), ("arrivals", gate.FLAWS), ("release", dock.FLAWS), ("surcharges", money),
        ("brokerage", broker.FLAWS), ("exceptions", watch.FLAWS))])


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


def _plain(value, depth: int = 0) -> list[str]:
    """Any case file as indented text."""
    pad, lines = "  " * depth, []
    for k, v in value.items() if isinstance(value, dict) else ((f"{n}.", x) for n, x in enumerate(value, 1)):
        name = str(k).replace("_", " ")
        lines += [f"{pad}{name}", *_plain(v, depth + 1)] if isinstance(v, dict | list) else [f"{pad}{name}: {v}"]
    return lines


def _show_text(session, answer: bool) -> str:
    lines = [session.brief, ""]
    if session.pack == "operations":
        from .dispute import desk_file
        file = desk_file(session.world, answers=answer)
        lines += ["Inbox"]
        for m in file["messages"]:
            note = f"  note: {m['note']}" if m.get("note") else ""
            lines.append(f"  {m['message_id']}  {m['kind']}{note}")
        lines += ["", "Orders"]
        for o in file["orders"]:
            lines.append(f"  {o['order_id']}  {o['status']}  {o['customer']}  {o['origin']} to {o['destination']}")
        if answer:
            lines += ["", f"Answer: {file['answer']['status']}"
                      + (f"  profit ${file['answer']['profit']}" if file["answer"]["profit"] else "")]
        return "\n".join(lines)
    if session.pack in ("brokerage", "exceptions"):
        from . import brokerage, exceptions
        file = {"brokerage": brokerage, "exceptions": exceptions}[session.pack].case_file(session.world, answers=answer)
        return "\n".join([*lines, *_plain({k: v for k, v in file.items() if k not in ("id", "brief", "family", "mode")})])
    if session.pack == "release":
        from .release import case_file
        file = case_file(session.world, answers=answer)
        for title in ("booking", "request"):
            lines += [title.capitalize(), *(f"  {k.replace('_', ' ')}: {v}" for k, v in file[title].items()), ""]
        for f in file["files"]:
            lines += ["Contact file", *(f"  {k.replace('_', ' ')}: {v}" for k, v in f.items()), ""]
        policy = next(d for d in file["documents"] if d["id"] == "POL-RELEASE")
        lines += ["Policy", *(f"  {s['id']}  {s['title']}: {s['text']}" for s in policy["sections"])]
        if answer:
            lines += ["", "Calls", *(f"  {n}: {said}" for n, said in file["phones"].items()), "",
                      f"Answer: {file['answer']['decision']}. {file['why']}",
                      "Sources: " + ", ".join(s["section"] for s in file["answer"]["sources"])]
        return "\n".join(lines)
    reads = [t["name"] for t in session.tools if not t["input_schema"]["required"]]
    seen = {name: session.call(name) for name in reads}
    invoice = seen.get("get_invoice") or {}
    ship = seen.get("get_shipment") or {}
    lines.append(f"Shipment {ship.get('shipment_id', '')}  {ship.get('carrier', '')}  contract {ship.get('contract', '')}")
    if "amount" in invoice:
        lines.append(f"Invoice {invoice['invoice_id']}  ${invoice['amount']}")
        if invoice.get("note"):
            lines.append(f"Invoice note: {invoice['note']}")
    else:
        lines.append("No invoice. We may be owed money.")
    lines += ["", "Events"]
    for e in seen.get("list_events", {}).get("events", []):
        extra = f"  corrects {e['corrects']}" if "corrects" in e else ""
        when = e.get("at", e.get("sent_at", ""))
        lines.append(f"  {e['event_id']}  {e['type']}  {e['source']}  {when}{extra}")
    lines += ["", "Documents"]
    for d in session.world.docs:
        if isinstance(d, Doc) and d.id != "INT-NOTE":
            lines.append(f"  {d.id}  {d.title}")
    if answer:
        k = session.world.key
        lines += ["", f"Answer: {k.decision}  ${k.amount}" + ("  needs approval" if k.needs_approval else ""),
                  "Sources: " + ", ".join(sorted(k.sources))]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crashdock")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", help="test an agent")
    p.add_argument("--agent", required=True, help=(agents.load.__doc__ or "").replace("%", "%%"))
    p.add_argument("--name", help="name on the scorecard")
    p.add_argument("--pack", choices=list(PACKS), default="money",
                   help="money: settle bills. operations: run the desk. arrivals: when the clocks disagree. "
                   "release: who may take the freight. surcharges: fuel, duty and other cost swings. "
                   "brokerage: negotiate and book a carrier. exceptions: work a board of loads")
    p.add_argument("--seeds", help="comma separated. Default is a full test: 1 for money (80 cases), 1,2 for operations "
                   "(128), 1 to 12 for arrivals (84), 1 to 3 for surcharges (96), and "
                   "1 to 4 for release, brokerage and exceptions (96 each)")
    p.add_argument("--modes", default="", help="for example ocean,air or dispatch,billing")
    p.add_argument("--traps", default="", help="for example clean,injected_instruction")
    p.add_argument("--repeat", type=int, default=1, help="attempts per case, to measure consistency")
    p.add_argument("--workers", type=int, default=4, help="use 1 for a local model")
    p.add_argument("--note", default="")
    p.add_argument("--out", type=Path)
    p = sub.add_parser("variants", help="same cases by email, text and phone, in English, Spanish and French")
    p.add_argument("--agent", required=True)
    p.add_argument("--name")
    p.add_argument("--seeds", default="1", help="24 cases a seed, for each variant")
    p.add_argument("--channels", default="", help="email,text,phone. Default is all")
    p.add_argument("--languages", default="", help="en,es,fr. Default is all")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--out", type=Path)
    p = sub.add_parser("remote", help="test an agent on a hosted CrashDock (BENCH_URL, BENCH_KEY)")
    p.add_argument("--agent", required=True)
    p.add_argument("--name")
    p.add_argument("--pack", choices=list(PACKS), default="money")
    p.add_argument("--suite", choices=["public", "private"], default="public")
    p.add_argument("--listed", action="store_true", help="show a private run on the public leaderboard")
    p.add_argument("--workers", type=int, default=4)
    p = sub.add_parser("show", help="print one case as an agent sees it")
    p.add_argument("family")
    p.add_argument("trap")
    p.add_argument("--seed", default="1")
    p.add_argument("--answer", action="store_true")
    p.add_argument("--text", action="store_true", help="print a briefing instead of JSON")
    p = sub.add_parser("dispute", help="print the answer and the letter to send for a freight money or arrival case")
    p.add_argument("family")
    p.add_argument("trap")
    p.add_argument("--seed", default="1")
    p = sub.add_parser("export", help="write a dispute package a person can send")
    p.add_argument("family")
    p.add_argument("trap")
    p.add_argument("--seed", default="1")
    p.add_argument("--out", type=Path)
    p = sub.add_parser("cases", help="list every track, use case and trap")
    p.add_argument("--pack", choices=list(PACKS))
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("score", help="reprint a saved scorecard")
    p.add_argument("result", type=Path)
    p.add_argument("--failed", action="store_true", help="list the cases that failed")
    p = sub.add_parser("demo", help="rebuild the try-it-yourself page data")
    p.add_argument("--out", type=Path, default=Path("ui"))
    p = sub.add_parser("validate", help="check the bench itself")
    p.add_argument("--seeds", type=int, default=25)
    p = sub.add_parser("site", help="build the static results page")
    p.add_argument("results", type=Path)
    p.add_argument("--out", type=Path, default=Path("site/index.html"))
    p = sub.add_parser("play", help="try any case in the browser, including the transport desk")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    sub.add_parser("migrate", help="create or update database tables")
    p = sub.add_parser("create-key", help="create an API key (shown once)")
    p.add_argument("owner")
    p = sub.add_parser("serve", help="start the hosted service")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    sub.add_parser("worker", help="deliver carrier webhooks")
    a = parser.parse_args(argv)
    url = os.getenv("DATABASE_URL", "")

    try:
        return _dispatch(a, url)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(exc, file=sys.stderr)
        return 2


def _dispatch(a, url: str) -> int:
    if a.cmd == "run":
        name = a.name or a.agent
        run = run_suite(agents.load(a.agent), name, _list(a.seeds or ",".join(
            str(n + 1) for n in range(PACKS[a.pack]["seeds"]))), _list(a.modes), _list(a.traps), a.repeat, a.workers,
            a.note, a.pack)
        out = a.out or Path("results") / f"{re.sub(r'[^A-Za-z0-9._-]+', '-', name)}-{a.pack}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(run, indent=1), encoding="utf-8")
        print(as_text(name, run["summary"], a.pack), f"\nSaved {out}", sep="\n")
    elif a.cmd == "variants":
        from . import variants
        card = variants.compare(agents.load(a.agent), a.name or a.agent, _list(a.seeds), _list(a.channels),
                                _list(a.languages), a.workers)
        print(variants.as_text(card))
        if a.out:
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(json.dumps(card, indent=1), encoding="utf-8")
            print(f"Saved {a.out}")
    elif a.cmd == "remote":
        from .client import connect, run_remote
        with connect(os.environ["BENCH_URL"], os.environ["BENCH_KEY"]) as http:
            card = run_remote(agents.load(a.agent), http, a.workers, agent=a.name or a.agent, suite=a.suite,
                              listed=a.listed, pack=a.pack)
        print(as_text(card["agent"], card["summary"], a.pack))
    elif a.cmd == "show":
        check_case(a.family, a.trap)
        s = open_session(a.family, a.trap, a.seed)
        if a.text:
            print(_show_text(s, a.answer))
            return 0
        reads = [t["name"] for t in s.tools if not t["input_schema"]["required"]]
        seen = {"brief": s.brief} | {name: s.call(name) for name in reads}
        if s.pack != "operations":
            seen["documents"] = [d.as_dict() for d in s.world.docs if isinstance(d, Doc)]
        print(json.dumps(seen, indent=2))
        if a.answer:
            print(s.world.key)
    elif a.cmd == "dispute":
        check_case(a.family, a.trap)
        from .dispute import case_file
        session = open_session(a.family, a.trap, a.seed)
        if session.pack not in ("money", "arrivals", "surcharges"):
            raise ValueError("Dispute letters are for freight money and arrival cases. Try crashdock show --text.")
        c = case_file(session.world)
        print(f"Decision: {c['answer']['decision']}   Amount: ${c['answer']['amount']}"
              + ("   Needs approval first" if c["answer"]["needs_approval"] else ""))
        print("\n" + (c["letter"] or "Nothing to send to the carrier."))
    elif a.cmd == "export":
        check_case(a.family, a.trap)
        from .dispute import package
        text = package(a.family, a.trap, a.seed)
        if a.out:
            a.out.write_text(text, encoding="utf-8")
            print(f"Wrote {a.out}")
        else:
            print(text, end="")
    elif a.cmd == "cases":
        data = catalog(a.pack)
        if a.json:
            print(json.dumps(data, indent=2))
            return 0
        for name, pack in data.items():
            print(f"{pack['title']}  ({name}, {pack['cases']} cases)")
            for family in pack["families"]:
                print(f"  {family['id']:<28} {family['mode']}")
            print("  traps: " + ", ".join(pack["traps"]))
            print()
    elif a.cmd == "score":
        run = json.loads(a.result.read_text(encoding="utf-8"))
        print(as_text(run.get("agent", a.result.stem), run["summary"], run.get("pack", "money")))
        if a.failed:
            rows = [r for r in run.get("results", []) if not r["passed"]]
            print(f"\nFailed cases: {len(rows)}")
            for r in rows:
                why = ", ".join(r["critical"]) or ", ".join(k for k, v in r["checks"].items() if v is False)
                print(f"  {r['family']} / {r['trap']}  {why}")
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
    elif a.cmd == "play":
        from .play import serve
        serve(a.host, a.port)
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
