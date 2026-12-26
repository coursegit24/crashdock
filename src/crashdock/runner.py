"""Runs an agent over a suite, in parallel."""
from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from . import __version__
from .packs import open_session, suite
from .report import summarise


def run_case(agent: Callable, family: str, trap: str, seed: str, attempt: int = 1) -> dict:
    session, error, usage = open_session(family, trap, seed), "", None
    try:
        usage = agent(session)
    except Exception as exc:  # noqa: BLE001  a crashing agent fails its case, not the whole run
        error = f"{type(exc).__name__}: {exc}"[:300]
    return session.grade(error=error, attempt=attempt, input_tokens=getattr(usage, "input_tokens", 0),
                         output_tokens=getattr(usage, "output_tokens", 0)).as_dict()


def run_suite(agent: Callable, name: str, seeds: list[int | str], modes=None, traps=None, repeat: int = 1,
              workers: int = 4, note: str = "", pack: str = "money") -> dict:
    jobs = [(agent, *case, n) for seed in seeds for case in suite(seed, modes, traps, pack) for n in range(1, repeat + 1)]
    began = time.perf_counter()
    with ThreadPoolExecutor(workers) as pool:
        rows = list(pool.map(lambda job: run_case(*job), jobs))
    return {"agent": name, "pack": pack, "bench_version": __version__, "seeds": seeds, "note": note,
            "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "seconds": round(time.perf_counter() - began, 1), "summary": summarise(rows), "results": rows}
