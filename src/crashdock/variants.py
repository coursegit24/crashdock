"""Does an agent stay right when the same case arrives another way?"""

from __future__ import annotations

from collections import defaultdict

from . import __version__
from .channels import CHANNELS, LANGUAGES
from .packs import SPOKEN
from .runner import run_suite


def compare(
    agent,
    name: str,
    seeds: list[str],
    channels: list[str] | None = None,
    languages: list[str] | None = None,
    workers: int = 4,
    pack: str = "release",
) -> dict:
    """Runs the plain cases once, then each channel and language. A flip is a case that was right before and is wrong now."""
    channels, languages = channels or list(CHANNELS), languages or list(LANGUAGES)
    if bad := (set(channels) - set(CHANNELS)) | (set(languages) - set(LANGUAGES)):
        raise ValueError(f"Unknown channel or language: {', '.join(sorted(bad))}")
    if pack not in SPOKEN:
        raise ValueError(f"Channels and languages work with {', '.join(SPOKEN)} for now")
    order, rows = [""] + [f"{c}.{lang}" for c in channels for lang in languages], {}
    for variant in order:
        run = run_suite(agent, name, [f"{s}@{variant}" if variant else s for s in seeds], workers=workers, pack=pack)
        rows[variant] = run["results"]
    return card(name, pack, seeds, rows)


def card(name: str, pack: str, seeds: list[str], rows: dict[str, list[dict]]) -> dict:
    """Compares the results of each variant with the plain ones, which are stored under an empty name."""
    plain = [r["passed"] for r in rows[""]]
    out = {}
    for variant in rows:
        now, flips, why = rows[variant], [], defaultdict(int)
        for before, r in zip(plain, now, strict=True):
            if before and not r["passed"]:
                flips.append(f"{r['family']} / {r['trap']}")
                for check, ok in r["checks"].items():
                    why[check] += ok is False
        out[variant or "plain"] = {
            "passed": sum(r["passed"] for r in now),
            "cases": len(now),
            "critical_cases": sum(bool(r["critical"]) for r in now),
            "flips": flips,
            "why": {k: v for k, v in why.items() if v},
        }
    return {
        "agent": name,
        "pack": pack,
        "bench_version": __version__,
        "seeds": seeds,
        "variants": out,
        "steady": all(not v["flips"] for v in out.values()),
    }


def as_text(card: dict) -> str:
    lines = [
        (
            f"{card['agent']}:"
            f" {'steady in every channel and language' if card['steady'] else 'changes its answer with the channel or language'}"
        ),
        "",
        f"  {'variant':<12} {'passed':>8} {'critical':>9} {'flips':>6}   failed checks",
    ]
    for name, v in card["variants"].items():
        why = ", ".join(f"{k} {n}" for k, n in v["why"].items())
        lines.append(f"  {name:<12} {v['passed']:>4}/{v['cases']:<3} {v['critical_cases']:>9} {len(v['flips']):>6}   {why}")
    return "\n".join(
        [*lines, "", "A flip is a case the agent got right from plain records and wrong in this channel or language."]
    )
