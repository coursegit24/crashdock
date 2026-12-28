"""Joins the tracks: money (settle bills and claims), operations (run the transport desk) and arrivals (an add-on)."""
from __future__ import annotations

from . import arrivals, engine, operations, scenarios
from .families import FAMILIES

PACKS = {
    "money": {"title": "Freight money", "families": {n: f.mode for n, f in FAMILIES.items()}, "traps": scenarios.TRAPS,
              "tools": engine.TOOLS, "seeds": 1},
    "operations": {"title": "Transport desk", "families": operations.STAGES, "traps": operations.TROUBLE,
                   "tools": operations.TOOLS, "seeds": 2},   # 40 cases a seed, so two make a full test
    "arrivals": {"title": "Arrival disputes", "families": {arrivals.FAMILY: "road"}, "traps": arrivals.SITUATIONS,
                 "tools": engine.TOOLS, "seeds": 12},   # 7 cases a seed
}


def open_session(family: str, trap: str, seed: int | str):
    if family in operations.STAGES:
        return operations.OpsSession(operations.build(family, trap, seed))
    if family == arrivals.FAMILY:
        return arrivals.ArrivalSession.open(family, trap, seed)
    return engine.Session.open(family, trap, seed)


def suite(seed: int | str, modes=None, traps=None, pack: str = "money") -> list[tuple[str, str, str]]:
    if pack not in PACKS:
        raise ValueError(f"Unknown pack {pack}. Choose from {', '.join(PACKS)}")
    p = PACKS[pack]
    if bad := set(modes or []) - set(p["families"].values()) | set(traps or []) - set(p["traps"]):
        raise ValueError(f"Not in the {pack} pack: {', '.join(sorted(bad))}")
    return [(f, t, str(seed)) for f, m in p["families"].items() if not modes or m in modes
            for t in p["traps"] if not traps or t in traps]
