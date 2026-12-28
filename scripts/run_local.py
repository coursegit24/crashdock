"""Scores a model served on this machine, one case at a time.

Each score and full conversation is saved as soon as a case finishes, so a long run can be stopped and resumed.
Start the model server first. The commands used for each model are in local_runs/README.md.

    python scripts/run_local.py --name "Muse Glimmer 1.5" --out local_runs/my-run --modes ocean
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

from crashdock.agents import llm
from crashdock.packs import PACKS, suite
from crashdock.report import as_text, summarise
from crashdock.runner import run_case

LOST_SERVER = ("ConnectError", "ReadError", "RemoteProtocolError")


def load(file: Path) -> dict[tuple, dict]:
    rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.exists() else []
    return {(r["family"], r["trap"]): r for r in rows}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", required=True)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--url", default="http://127.0.0.1:8080/v1")
    p.add_argument("--model", default="local")
    p.add_argument("--pack", choices=list(PACKS), default="money")
    p.add_argument("--modes", type=lambda s: s.split(","))
    p.add_argument("--traps", type=lambda s: s.split(","))
    p.add_argument("--case-minutes", type=float, default=45, help="a model stuck in a loop fails the case")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    scores, limit = a.out / "scores.jsonl", a.case_minutes * 60
    cases = suite("1", a.modes, a.traps, a.pack)
    done, turns, began = load(scores), [], 0.0

    def record(response: httpx.Response) -> None:
        response.read()
        turns.append((json.loads(response.request.content), json.loads(response.text)))
        if time.perf_counter() - began > limit:
            raise TimeoutError(f"Over the limit of {a.case_minutes:g} minutes for one case")

    with httpx.Client(base_url=a.url, timeout=limit, event_hooks={"response": [record]}) as client:
        agent = llm.agent("openai", a.model, client)
        for family, trap, seed in cases:
            if (family, trap) in done:
                continue
            turns.clear()
            began = time.perf_counter()
            row = run_case(agent, family, trap, seed)
            if row["error"].startswith(LOST_SERVER):
                sys.exit("The model server stopped answering. Finished cases are saved, so run this again to carry on.")
            row["took_seconds"] = round(time.perf_counter() - began)
            replies = [c["message"] for _, reply in turns for c in reply.get("choices", [])]
            chat = {"score": row, "conversation": [*(turns[-1][0]["messages"] if turns else []), *replies[-1:]],
                    "thinking": [m.get("reasoning_content") for m in replies]}
            (a.out / f"{family}-{trap}.json").write_text(json.dumps(chat, indent=1) + "\n", encoding="utf-8")
            with scores.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            done[family, trap] = row
            print(f"{'PASS' if row['passed'] else 'FAIL'}  {family} / {trap}  {row['took_seconds'] / 60:.0f} min", flush=True)
    print("\n" + as_text(a.name, summarise([done[c[:2]] for c in cases])))


if __name__ == "__main__":
    main()
