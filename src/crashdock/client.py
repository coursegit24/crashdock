"""Runs any agent against a hosted CrashDock. The agent sees the same Session interface as locally."""
from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx

from .arrivals import ArrivalSession
from .brokerage import BookingSession
from .engine import Session, SurchargeSession
from .exceptions import BoardSession
from .operations import OpsSession
from .release import ReleaseSession

PACK_SESSIONS = {"money": Session, "operations": OpsSession, "arrivals": ArrivalSession,
                 "release": ReleaseSession, "surcharges": SurchargeSession,
                 "brokerage": BookingSession, "exceptions": BoardSession}
FINAL = ("submit_decision", "request_approval", "finish", "book_carrier", "pass_to_person")


class RemoteSession:
    def __init__(self, http: httpx.Client, session_id: str):
        self.http, self.id, self.outcome = http, session_id, None
        info = self._get(f"/api/sessions/{session_id}")
        self.brief, self.case_id, self.pack = info["brief"], info["case_id"], info["pack"]
        pack = PACK_SESSIONS[self.pack]
        self.tools, self.hint = pack.tools, pack.hint

    def _get(self, path: str) -> dict:
        reply = self.http.get(path)
        reply.raise_for_status()
        return reply.json()

    def call(self, name: str, args: dict | None = None) -> dict:
        reply = self.http.post(f"/api/sessions/{self.id}/tools/{name}", json={"args": args or {}})
        reply.raise_for_status()
        answer = reply.json()
        if name in FINAL and "status" in answer:
            self.outcome = answer
        return answer


def connect(url: str, key: str) -> httpx.Client:
    return httpx.Client(base_url=url, headers={"X-API-Key": key}, timeout=60)


def run_remote(agent: Callable, http: httpx.Client, workers: int = 4, /, **options) -> dict:
    reply = http.post("/api/runs", json=options)
    reply.raise_for_status()
    run = reply.json()

    def one(session_id: str) -> None:
        try:
            agent(RemoteSession(http, session_id))
        except Exception as exc:  # noqa: BLE001  one crash must not end the run
            print(f"Session {session_id} failed: {type(exc).__name__}: {exc}")
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, run["sessions"]))
    done = http.post(f"/api/runs/{run['run_id']}/close")
    done.raise_for_status()
    return done.json()
