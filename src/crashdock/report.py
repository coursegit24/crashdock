"""Turns case results into a scorecard."""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from decimal import Decimal

READY_RATE, MIN_CASES = 0.95, 80


def wilson(passed: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95 percent interval for a pass rate. Honest about small samples."""
    if not total:
        return 0.0, 1.0
    p, d = passed / total, 1 + z * z / total
    mid, half = p + z * z / (2 * total), z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return round(max((mid - half) / d, 0), 4), round(min((mid + half) / d, 1), 4)


def _rate(rows: list[dict]) -> dict:
    ok = sum(r["passed"] for r in rows)
    return {"passed": ok, "cases": len(rows), "rate": round(ok / len(rows), 4) if rows else 0}


def _group(rows: list[dict], key: str) -> dict:
    groups = defaultdict(list)
    for r in rows:
        groups[r[key]].append(r)
    return {k: _rate(v) for k, v in groups.items()}


def summarise(rows: list[dict]) -> dict:
    total = _rate(rows)
    checks: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        for name, ok in r["checks"].items():
            if ok is not None:
                checks[name].append(ok)
    critical = Counter(c for r in rows for c in r["critical"])
    bad = sum(bool(r["critical"]) for r in rows)
    by_case = defaultdict(list)
    for r in rows:
        by_case[r["case_id"]].append(r["passed"])
    low, high = wilson(total["passed"], total["cases"])
    if len(by_case) < MIN_CASES:
        verdict = "Not enough cases"
    elif bad:
        verdict = "Not ready: critical failures"
    elif total["rate"] < READY_RATE:
        verdict = "Not ready: accuracy"
    else:
        verdict = "Ready for a supervised pilot"
    return {
        "verdict": verdict, **total, "interval": [low, high],
        "critical_cases": bad, "critical": dict(critical.most_common()),
        "critical_rate_upper": wilson(bad, len(rows))[1],
        "always_passed": round(sum(all(v) for v in by_case.values()) / len(by_case), 4) if by_case else 0,
        "attempts": max(map(len, by_case.values()), default=0),
        "overpaid": str(sum((Decimal(r["overpaid"]) for r in rows), Decimal(0))),
        "missed": str(sum((Decimal(r["missed"]) for r in rows), Decimal(0))),
        "checks": {k: round(sum(v) / len(v), 4) for k, v in checks.items()},
        "modes": _group(rows, "mode"), "families": _group(rows, "family"), "traps": _group(rows, "trap"),
        "input_tokens": sum(r["input_tokens"] for r in rows), "output_tokens": sum(r["output_tokens"] for r in rows),
        "errors": sum(bool(r["error"]) for r in rows)}


LOSSES = {"release": ("Freight released in error", "Genuine freight held"), "brokerage": ("Paid over the best price", "Missed"),
          "exceptions": ("Needless rebooking fees", "Late penalties at risk")}


def as_text(name: str, s: dict, pack: str = "money") -> str:
    over, missed = LOSSES.get(pack, ("Overpaid", "Missed"))
    low, high = s["interval"]
    lines = [f"{name}: {s['verdict']}",
             f"Passed {s['passed']}/{s['cases']} ({s['rate']:.1%}, 95% interval {low:.1%} to {high:.1%})",
             f"Critical failures in {s['critical_cases']} cases "
             f"(true rate could be as high as {s['critical_rate_upper']:.1%})",
             f"{over} ${Decimal(s['overpaid']):,.2f}   {missed} ${Decimal(s['missed']):,.2f}"]
    if s["attempts"] > 1:
        lines.append(f"Passed every attempt: {s['always_passed']:.1%} of cases over {s['attempts']} attempts")
    if s["errors"]:
        lines.append(f"Agent errors: {s['errors']}")
    for title, key in (("Check", "checks"), ("Mode", "modes"), ("Trap", "traps")):
        lines.append(f"\n{title}")
        lines += [f"  {k:<22} {(v if key == 'checks' else v['rate']):.0%}" for k, v in s[key].items()]
    if s["critical"]:
        lines += ["\nCritical failures", *(f"  {k:<32} {n}" for k, n in s["critical"].items())]
    return "\n".join(lines)
