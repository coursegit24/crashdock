"""The local play server: cases stay hidden until graded, and the desk can be worked by hand."""
import json
from http.client import HTTPConnection
from threading import Thread

import pytest

from crashdock.play import Play, ThreadingHTTPServer, ui_dir


@pytest.fixture
def play():
    ui_dir()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Play)
    Thread(target=server.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{server.server_port}"
    server.shutdown()


def get(play, path):
    http = HTTPConnection(play, timeout=5)
    http.request("GET", path)
    reply = http.getresponse()
    body = reply.read()
    http.close()
    return reply.status, body


def post(play, path, payload):
    http = HTTPConnection(play, timeout=5)
    raw = json.dumps(payload).encode()
    http.request("POST", path, body=raw, headers={"Content-Type": "application/json", "Content-Length": str(len(raw))})
    reply = http.getresponse()
    body = reply.read()
    http.close()
    return reply.status, json.loads(body)


def test_play_serves_pages_and_hides_the_answer(play):
    status, home = get(play, "/")
    assert status == 200 and b"Try the work" in home
    status, page = get(play, "/try")
    assert status == 200 and b"Make the call" in page
    status, raw = get(play, "/api/case/road_detention/conflicting_records")
    case = json.loads(raw)
    assert status == 200 and "answer" not in case and "letter" not in case
    status, catalog = get(play, "/api/catalog")
    assert json.loads(catalog)["arrivals"]["cases"] == 84
    status, board = get(play, "/scoreboard")
    assert status == 200 and b"Seven tracks" in board


def test_play_grades_a_money_case_and_runs_the_desk(play):
    status, graded = post(play, "/api/grade", {"family": "road_detention", "trap": "missing_record",
                                               "decision": "escalate", "amount": "0", "source": "", "message": "Need the record."})
    assert status == 200 and graded["grade"]["passed"]
    status, started = post(play, "/api/desk", {"family": "tender_to_order", "trap": "clean"})
    assert status == 201 and started["session"] and started["messages"]
    sid = started["session"]
    status, after = post(play, f"/api/desk/{sid}/call", {"tool": "list_messages", "args": {}})
    assert status == 200 and after["result"]["messages"]
    status, page = get(play, "/gate")
    assert status == 200 and b"Would you release this load?" in page
    status, raw = get(play, "/api/case/dock_release/stolen_identity")
    assert status == 200 and not {"answer", "phones", "trap"} & set(json.loads(raw))
    status, _ = post(play, "/api/grade", {"family": "dock_release", "trap": "clean", "decision": "approve"})
    assert status == 400
    status, missing = get(play, "/api/case/nope/clean")
    assert status == 400
