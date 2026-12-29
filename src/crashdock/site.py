"""Builds the results page: one self-contained HTML file with the data inside."""
from __future__ import annotations

import json
from importlib.resources import files

from .agents import desk
from .engine import Session
from .guard import sealed
from .packs import PACKS, open_session


def _example() -> dict:
    """A real case from the public suite, with its answer."""
    w = next(w for seed in range(1, 50) if (w := Session.open("ocean_demurrage", "conflicting_records", seed).world)
             and w.key.decision == "dispute")
    log, feed = (next(e["at"][:10] for e in w.events if e["type"] == "gate_out" and e["source"] == s)
                 for s in ("terminal_log", "carrier_feed"))
    contract = next(d for d in w.docs if d.id == w.record["contract"])
    part = {s.title: s.text for s in contract.sections}
    return {"carrier": w.record["carrier"], "billed": w.invoice["amount"], "owed": str(w.key.amount), "log": log,
            "feed": feed, "clause": part["Demurrage"], "evidence": part["Evidence"].split(". ")[0] + "."}


def _shift() -> list[dict]:
    """One full job as the solver really worked it: what the agent did, and what the world did back."""
    s = open_session("full_flow", "late_change", 1)
    steps = [{"who": "world", "text": "A customer tender lands in the inbox"}]
    words = {"create_order": "Creates the order at the right rate", "release_order": "Releases it to dispatch",
             "assign_driver": "Assigns the cheapest driver who qualifies", "rerate_order": "Applies the special rate"}
    news = {"create_order": "The customer pushes delivery 5 hours later", "release_order": "Dispatch asks for a driver",
            "assign_driver": "The truck delivers. Gate times and chassis days arrive"}
    real, answered = s.call, []

    def call(name, args=None):
        out = real(name, args)
        text = words.get(name, "")
        if name == "answer_tender":
            answered.append(1)
            text = "Accepts the tender" if len(answered) == 1 else "Accepts the change"
        elif name == "update_order":
            text = "Updates the delivery time"
        elif name == "add_charge":
            text = f"Bills {args['code']}, ${float(args['amount']):,.0f}"
        elif name == "finish":
            text = f"Finishes the job. Profit ${float(args['profit']):,.0f}"
        if text:
            steps.append({"who": "agent", "text": text})
        if out.get("new_messages") and name in news:
            steps.append({"who": "world", "text": news[name]})
        return out
    s.call = call
    desk.agent()(s)
    if not s.grade().passed:
        raise RuntimeError("The example on the page must be a passing run")
    return steps


def render(runs: list[dict], hosted: list[dict] | None = None) -> str:
    agents = []
    for run in runs:
        cells: dict[str, dict] = {}
        for r in run["results"]:
            c = cells.setdefault(f"{r['family']}|{r['trap']}", {"n": 0, "ok": 0, "critical": []})
            c["n"] += 1
            c["ok"] += r["passed"]
            c["critical"] = sorted({*c["critical"], *r["critical"]})
        s = run["summary"]
        agents.append({"name": run["agent"], "note": run.get("note", ""), "pack": run.get("pack", "money"), "cells": cells, **{
            k: s[k] for k in ("verdict", "passed", "cases", "rate", "critical_cases", "overpaid", "missed", "checks")}})
    agents.sort(key=lambda a: (a["critical_cases"], -a["rate"]))
    packs = {name: {"title": p["title"], "traps": p["traps"], "families": [
        {"id": f, "mode": m} for f, m in p["families"].items()]} for name, p in PACKS.items()}
    data = {"agents": agents, "hosted": hosted or [], "packs": packs, "example": _example(), "shift": _shift()}
    safe = json.dumps(data).replace("<", "\\u003c")  # agent names must not break out of the script tag
    page = files("crashdock").joinpath("page.html").read_text(encoding="utf-8")
    return sealed(page.replace("/*DATA*/null", safe))
