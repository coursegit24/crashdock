"""MCP server, so any MCP agent can take the test.

BENCH_PACK is money (default), operations, arrivals, release, surcharges, brokerage or exceptions.
Local:  BENCH_SEED, BENCH_MODES and BENCH_OUT (where to write the scorecard).
Hosted: BENCH_URL and BENCH_KEY. Set BENCH_SUITE=private for unseen cases.
"""
from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
from threading import Lock

from mcp.server import MCPServer

from .client import RemoteSession, connect
from .packs import PACKS, open_session, suite
from .report import summarise


class State:
    """One run per server process."""

    def __init__(self, pack: str):
        self.pack, self.lock, self.session, self.rows, self.http = pack, Lock(), None, [], None
        self.agent = os.getenv("BENCH_AGENT") or "mcp agent"
        modes = [m for m in os.getenv("BENCH_MODES", "").split(",") if m] or None
        if os.getenv("BENCH_URL"):
            self.http = connect(os.environ["BENCH_URL"], os.environ["BENCH_KEY"])
            reply = self.http.post("/api/runs", json={"agent": self.agent, "modes": modes, "pack": pack,
                                                      "suite": os.getenv("BENCH_SUITE") or "public"})
            reply.raise_for_status()
            run = reply.json()
            self.run_id, self.queue = run["run_id"], run["sessions"]
        else:
            seeds = os.getenv("BENCH_SEED") or ",".join(str(n + 1) for n in range(PACKS[pack]["seeds"]))
            self.queue = [case for s in seeds.split(",") for case in suite(s, modes, pack=pack)]
        self.total = len(self.queue)

    def next(self) -> dict:
        with self.lock:
            if self.session and not self.session.outcome:
                return {"error": "Finish the current case first", "brief": self.session.brief}
            if not self.queue:
                return self.finish()
            item = self.queue.pop(0)
            self.session = RemoteSession(self.http, item) if self.http else open_session(*item)
            return {"case": self.total - len(self.queue), "of": self.total, "brief": self.session.brief}

    def call(self, name: str, args: dict) -> dict:
        with self.lock:
            if not self.session or self.session.outcome:
                return {"error": "Call next_case first"}
            answer = self.session.call(name, args)
            if self.session.outcome and not self.http:
                self.rows.append(self.session.grade().as_dict())
            return answer

    def finish(self) -> dict:
        if self.http:
            reply = self.http.post(f"/api/runs/{self.run_id}/close")
            reply.raise_for_status()
            return {"done": True, "run_id": self.run_id}
        out = Path(os.getenv("BENCH_OUT") or f"results/mcp-{self.pack}.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"agent": self.agent, "pack": self.pack, "summary": summarise(self.rows),
                                   "results": self.rows}, indent=1), encoding="utf-8")
        return {"done": True, "scorecard": str(out)}


def build_server(pack: str) -> MCPServer:
    """The MCP tools are made from the same definitions every other agent gets."""
    server = MCPServer("crashdock", instructions="Call next_case, work the case with the other tools, finish it, then call "
                       "next_case again until it says done.")
    state: list[State] = []

    def current() -> State:
        if not state:
            state.append(State(pack))
        return state[0]

    def next_case() -> dict:
        """Get the next case. Call this first, and again after finishing each case."""
        return current().next()
    server.add_tool(next_case)

    for spec in PACKS[pack]["tools"]:
        def run(_name=spec["name"], **args) -> dict:
            return current().call(_name, args)
        names = list(spec["input_schema"]["properties"])
        run.__name__, run.__doc__ = spec["name"], spec["description"]
        run.__signature__ = inspect.Signature(
            [inspect.Parameter(n, inspect.Parameter.KEYWORD_ONLY, annotation=str) for n in names], return_annotation=dict)
        run.__annotations__ = dict.fromkeys(names, str) | {"return": dict}
        hints = "; ".join(f"{n}: {' or '.join(p.get('enum', [])) or p.get('description', '')}"
                          for n, p in spec["input_schema"]["properties"].items() if p.get("enum") or p.get("description"))
        server.add_tool(run, name=spec["name"], description=f"{spec['description']} {hints}".strip())
    return server


if __name__ == "__main__":
    pack = os.getenv("BENCH_PACK") or "money"
    if pack not in PACKS:
        raise SystemExit(f"Unknown BENCH_PACK {pack}. Choose from {', '.join(PACKS)}")
    build_server(pack).run()
