import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from crashdock import agents, store, webhooks  # noqa: E402
from crashdock.api import create_app  # noqa: E402
from crashdock.client import RemoteSession, run_remote  # noqa: E402


@pytest.fixture
def client(db):
    with TestClient(create_app(db)) as c:
        with store.connect(db) as conn:
            c.headers["X-API-Key"] = store.create_key(conn, "Tallow Home")
        yield c


def test_hosted_arrivals_run_matches_a_local_one(client):
    card = run_remote(agents.load("reference"), client, 4, agent="reference", suite="private", listed=True, pack="arrivals")
    assert card["summary"]["passed"] == card["summary"]["cases"] == 84
    board = client.get("/api/leaderboard").json()
    assert board[0]["pack"] == "arrivals" and board[0]["passed"] == 84
    tools = client.get("/api/tools", params={"pack": "arrivals"}).json()
    assert {t["name"] for t in tools} >= {"get_invoice", "submit_decision"}


@pytest.mark.parametrize("pack", ["release", "surcharges", "brokerage", "exceptions"])
def test_the_newer_tracks_run_hosted(client, pack):
    """Release cases must remember, between requests, which numbers were called."""
    card = run_remote(agents.load("reference"), client, 4, agent="reference", suite="private", listed=True, pack=pack)
    assert card["summary"]["passed"] == card["summary"]["cases"] == 96
    assert client.get("/api/leaderboard").headers["X-Content-Type-Options"] == "nosniff"
    refused = client.post("/api/runs", json={"agent": "x", "pack": pack, "modes": ["ocean"]})
    assert refused.status_code == 422


def test_hosted_run_matches_a_local_one(client):
    card = run_remote(agents.load("reference"), client, 4, agent="reference", suite="private", listed=True)
    assert card["summary"]["passed"] == 80 and len(card["seed"]) == 32
    board = client.get("/api/leaderboard").json()
    assert board[0]["rank"] == 1 and board[0]["passed"] == 80 and board[0]["owner"] == "Tallow Home"
    assert "Tallow Home" in client.get("/").text


def test_only_full_private_listed_runs_are_ranked(client):
    trusting = agents.load("trusting")
    run_remote(trusting, client, agent="a", suite="public", listed=True)
    run_remote(trusting, client, agent="b", suite="private", listed=True, modes=["air"])
    run_remote(trusting, client, agent="c", suite="private")
    assert client.get("/api/leaderboard").json() == []


def test_leaderboard_uses_the_latest_run_not_the_best(client):
    for name in ("reference", "trusting"):
        run_remote(agents.load(name), client, agent="same name", suite="private", listed=True)
    board = client.get("/api/leaderboard").json()
    assert len(board) == 1 and board[0]["passed"] == 0


def test_nothing_leaks_while_a_run_is_open(client):
    run = client.post("/api/runs", json={"agent": "x", "suite": "private", "modes": ["air"]}).json()
    status = client.get(f"/api/runs/{run['run_id']}").json()
    assert status == {"run_id": run["run_id"], "status": "running", "cases_left": 16}
    assert set(client.get(f"/api/sessions/{run['sessions'][0]}").json()) == {"session_id", "case_id", "brief", "finished", "pack"}
    closed = client.post(f"/api/runs/{run['run_id']}/close").json()
    assert closed["summary"]["passed"] == 0 and closed["summary"]["cases"] == 16  # unanswered means failed


def test_keys_are_private_and_checked(client, db):
    run = client.post("/api/runs", json={"agent": "x", "modes": ["air"]}).json()
    with store.connect(db) as c:
        other = {"X-API-Key": store.create_key(c, "Someone else")}
        assert not c.execute("SELECT 1 FROM api_keys WHERE key_hash LIKE 'cd!_%' ESCAPE '!'").fetchone()
    session = run["sessions"][0]
    for method, path in [("GET", f"/api/runs/{run['run_id']}"), ("POST", f"/api/runs/{run['run_id']}/close"),
                         ("GET", f"/api/sessions/{session}"), ("POST", f"/api/sessions/{session}/tools/get_invoice")]:
        body = {"json": {}} if method == "POST" else {}
        assert client.request(method, path, headers=other, **body).status_code == 404
        assert client.request(method, path, headers={"X-API-Key": "bad"}, **body).status_code == 401


def test_simultaneous_submissions_count_once(client, db):
    run = client.post("/api/runs", json={"agent": "x", "modes": ["air"]}).json()
    path = f"/api/sessions/{run['sessions'][0]}/tools/submit_decision"
    body = {"args": {"decision": "escalate", "amount": "0", "source": "", "message": ""}}
    with ThreadPoolExecutor(8) as pool:
        replies = list(pool.map(lambda _: client.post(path, json=body).json(), range(8)))
    assert sum("status" in r for r in replies) == 1
    with store.connect(db) as c:
        assert c.execute("SELECT count(*) AS n FROM results").fetchone()["n"] == 1


def test_limits(client, monkeypatch):
    big = {"args": {"query": "x" * 70000}}
    run = client.post("/api/runs", json={"agent": "x", "modes": ["air"]}).json()
    assert client.post(f"/api/sessions/{run['sessions'][0]}/tools/search_documents", json=big).status_code == 413
    assert client.post("/api/runs", json={"agent": "<b>", "modes": ["air"]}).status_code == 422
    monkeypatch.setattr(store, "DAILY_RUNS", 1)
    assert client.post("/api/runs", json={"agent": "x", "modes": ["air"]}).status_code == 429


@pytest.mark.parametrize("url,ok", [
    ("https://hooks.example.com/x", True), ("http://hooks.example.com/x", False), ("https://evil.com/", False),
    ("https://hooks.example.com:8443/", False), ("https://hooks.example.com@evil.com/", False),
    ("http://169.254.169.254/latest", False), ("file:///etc/passwd", False), ("https://[bad", False)])
def test_webhook_targets(monkeypatch, url, ok):
    monkeypatch.setenv("WEBHOOK_HOSTS", "hooks.example.com")
    assert webhooks.allowed(url) is ok
    monkeypatch.setenv("WEBHOOK_HOSTS", "")
    assert not webhooks.allowed(url)


def test_webhooks_are_signed_retried_and_repeated(client, db, monkeypatch):
    monkeypatch.setenv("WEBHOOK_HOSTS", "hooks.example.com")
    run = client.post("/api/runs", json={"agent": "x", "modes": ["ocean"], "webhook_url": "https://hooks.example.com/"}).json()
    got, failed = [], []

    def handle(request):
        good = webhooks.sign(run["webhook_secret"], request.headers["X-Timestamp"], request.content)
        assert request.headers["X-Signature"] == good
        if not failed:
            failed.append(1)
            return httpx.Response(500)
        got.append(json.loads(request.content))
        return httpx.Response(204)

    http = httpx.Client(transport=httpx.MockTransport(handle))
    while webhooks.deliver_one(db, http):
        pass
    with store.connect(db) as c:
        waiting = c.execute("SELECT attempts, error FROM deliveries WHERE delivered_at IS NULL").fetchall()
        assert waiting == [{"attempts": 1, "error": "HTTP 500"}]
        c.execute("UPDATE deliveries SET next_attempt_at = now()")
    while webhooks.deliver_one(db, http):
        pass
    for sid in run["sessions"]:
        events = [g["event"] for g in got if g["session_id"] == sid]
        ids = [e["event_id"] for e in events]
        assert len(ids) > len(set(ids))  # every case repeats an event
        assert sorted(ids) == sorted(e["event_id"] for e in RemoteSession(client, sid).call("list_events")["events"])
