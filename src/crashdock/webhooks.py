"""Carrier webhooks: signed, retried and at least once, with repeats and no promise of order.

The operator lists the hosts that may receive them. Without that list the feature is off, because a
server that calls any address a user types can be turned against its own network.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from urllib.parse import urlsplit

import httpx
import psycopg

from .store import connect

MAX_ATTEMPTS = 6


def sign(secret: str, timestamp: str, body: bytes) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def allowed(url: str) -> bool:
    hosts = {h.strip().lower() for h in os.getenv("WEBHOOK_HOSTS", "").split(",") if h.strip()}
    try:
        u = urlsplit(url)
        host = (u.hostname or "").lower()
        port = u.port
    except ValueError:
        return False
    if host not in hosts or u.username or u.password:
        return False
    local = host in ("localhost", "127.0.0.1")
    return u.scheme == "https" and port in (None, 443) or local and u.scheme == "http"


def deliver_one(url: str, client: httpx.Client) -> bool:
    """Send one due event. Returns False when there is nothing to do."""
    with connect(url) as c:
        row = c.execute(
            "SELECT d.id, d.payload, d.attempts, r.webhook_url, r.webhook_secret FROM deliveries d "
            "JOIN sessions s ON s.id = d.session_id JOIN runs r ON r.id = s.run_id "
            "WHERE d.delivered_at IS NULL AND d.attempts < %s AND d.next_attempt_at <= now() "
            "ORDER BY d.next_attempt_at, d.id FOR UPDATE OF d SKIP LOCKED LIMIT 1", (MAX_ATTEMPTS,)).fetchone()
        if not row:
            return False
        error = ""
        if not allowed(row["webhook_url"]):
            error = "Host is not allowed"
        else:
            body, stamp = json.dumps(row["payload"]).encode(), str(int(time.time()))
            try:
                reply = client.post(row["webhook_url"], content=body, headers={
                    "Content-Type": "application/json", "X-Timestamp": stamp,
                    "X-Signature": sign(row["webhook_secret"], stamp, body)})
                if not reply.is_success:
                    error = f"HTTP {reply.status_code}"
            except httpx.HTTPError as exc:
                error = type(exc).__name__
        if error:
            c.execute("UPDATE deliveries SET attempts = attempts + 1, error = %s, "
                      "next_attempt_at = now() + make_interval(secs => 5 * power(4, attempts)) WHERE id = %s",
                      (error, row["id"]))
        else:
            c.execute("UPDATE deliveries SET attempts = attempts + 1, delivered_at = now(), error = NULL "
                      "WHERE id = %s", (row["id"],))
        return True


def run_worker(url: str, poll_seconds: float = 1) -> None:
    print("Webhook worker started", flush=True)
    with httpx.Client(timeout=10, follow_redirects=False) as client:
        while True:
            try:
                if deliver_one(url, client):
                    continue
            except psycopg.Error as exc:
                print(f"Database problem, retrying: {exc}", flush=True)
            time.sleep(poll_seconds)
