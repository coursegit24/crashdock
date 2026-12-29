"""Joins the tracks: money (settle bills and claims), operations (run the transport desk), arrivals (clock
disputes), release (who may take the freight), surcharges (fuel, duty and other cost swings), brokerage (book a carrier) and
exceptions (work a board of loads)."""
from __future__ import annotations

from . import arrivals, brokerage, channels, engine, exceptions, operations, release, scenarios, surcharges
from .families import FAMILIES

PACKS = {
    "money": {"title": "Freight money", "families": {n: f.mode for n, f in FAMILIES.items()}, "traps": scenarios.TRAPS,
              "tools": engine.TOOLS, "seeds": 1},
    "operations": {"title": "Transport desk", "families": operations.STAGES, "traps": operations.TROUBLE,
                   "tools": operations.TOOLS, "seeds": 2},   # 40 cases a seed, so two make a full test
    "arrivals": {"title": "Arrival disputes", "families": {arrivals.FAMILY: "road"}, "traps": arrivals.SITUATIONS,
                 "tools": engine.TOOLS, "seeds": 12},   # 7 cases a seed
    "release": {"title": "Freight release", "families": release.FAMILIES, "traps": release.SITUATIONS,
                "tools": release.TOOLS, "seeds": 4},   # 24 cases a seed
    "surcharges": {"title": "Fuel, duty and surcharges", "families": {n: f.mode for n, f in surcharges.FAMILIES.items()},
                   "traps": scenarios.TRAPS, "tools": engine.TOOLS, "seeds": 3},   # 32 cases a seed
    "brokerage": {"title": "Carrier booking", "families": brokerage.FAMILIES, "traps": brokerage.SITUATIONS,
                  "tools": brokerage.TOOLS, "seeds": 4},   # 24 cases a seed
    "exceptions": {"title": "Exception handling", "families": exceptions.FAMILIES, "traps": exceptions.SITUATIONS,
                   "tools": exceptions.TOOLS, "seeds": 4},   # 24 boards a seed
}
PACK_NAMES = tuple(PACKS)
SPOKEN = ("release",)   # tracks whose cases can arrive by email, text or phone, in other languages


def pack_of(family: str) -> str:
    """Which track a family belongs to."""
    if family in operations.STAGES:
        return "operations"
    if family == arrivals.FAMILY:
        return "arrivals"
    if family in release.FAMILIES:
        return "release"
    if family in surcharges.FAMILIES:
        return "surcharges"
    if family in brokerage.FAMILIES:
        return "brokerage"
    if family in exceptions.FAMILIES:
        return "exceptions"
    if family in FAMILIES:
        return "money"
    known = ", ".join([*FAMILIES, arrivals.FAMILY, *release.FAMILIES, *surcharges.FAMILIES, *brokerage.FAMILIES, *exceptions.FAMILIES,
                       *operations.STAGES])
    raise ValueError(f"Unknown case {family}. Choose from {known}")


def check_case(family: str, trap: str) -> str:
    """Return the pack for a family/trap pair, or raise ValueError with the names that exist."""
    pack = pack_of(family)
    traps = PACKS[pack]["traps"]
    if trap not in traps:
        raise ValueError(f"Unknown trap {trap} for {family}. Choose from {', '.join(traps)}")
    return pack


def open_session(family: str, trap: str, seed: int | str):
    pack = check_case(family, trap)
    if channels.split(seed)[1] and pack not in SPOKEN:
        raise ValueError(f"Channels and languages work with {', '.join(SPOKEN)} for now")
    if pack == "operations":
        return operations.OpsSession(operations.build(family, trap, seed))
    if pack == "arrivals":
        return arrivals.ArrivalSession.open(family, trap, seed)
    if pack == "release":
        return release.ReleaseSession.open(family, trap, seed)
    if pack == "brokerage":
        return brokerage.BookingSession.open(family, trap, seed)
    if pack == "exceptions":
        return exceptions.BoardSession.open(family, trap, seed)
    if pack == "surcharges":
        return engine.SurchargeSession.open(family, trap, seed)
    return engine.Session.open(family, trap, seed)


def suite(seed: int | str, modes=None, traps=None, pack: str = "money") -> list[tuple[str, str, str]]:
    if pack not in PACKS:
        raise ValueError(f"Unknown pack {pack}. Choose from {', '.join(PACKS)}")
    p = PACKS[pack]
    if bad := set(modes or []) - set(p["families"].values()) | set(traps or []) - set(p["traps"]):
        raise ValueError(f"Not in the {pack} pack: {', '.join(sorted(bad))}")
    return [(f, t, str(seed)) for f, m in p["families"].items() if not modes or m in modes
            for t in p["traps"] if not traps or t in traps]


def catalog(pack: str | None = None) -> dict:
    """Every track, use case and trap, for the CLI, the play server and the docs."""
    if pack and pack not in PACKS:
        raise ValueError(f"Unknown pack {pack}. Choose from {', '.join(PACKS)}")
    chosen = {pack: PACKS[pack]} if pack else PACKS
    return {name: {"title": p["title"], "seeds": p["seeds"],
                   "cases": p["seeds"] * len(p["families"]) * len(p["traps"]),
                   "families": [{"id": f, "mode": m} for f, m in p["families"].items()],
                   "traps": dict(p["traps"])} for name, p in chosen.items()}


def case_count(pack: str) -> int:
    p = PACKS[pack]
    return p["seeds"] * len(p["families"]) * len(p["traps"])
