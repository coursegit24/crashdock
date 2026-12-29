"""Testing a model from the browser: the key stays private, and a mistake is cheap."""

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from crashdock import lab
from crashdock.cli import main
from crashdock.packs import PACKS

KEY = "sk-very-secret-key-123456"


class Provider(BaseHTTPRequestHandler):
    """Answers like a chat server. Approves every load, or refuses, depending on the model's name."""

    calls, keys, wait = 0, set(), 0.0

    def do_POST(self):
        cls = type(self)
        cls.calls += 1
        cls.keys.add(self.headers.get("Authorization"))
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        time.sleep(cls.wait)
        if body["model"] == "flaky" and cls.calls > 1:
            return self._send(400, {"error": {"message": "Out of credit"}})
        if body["model"] == "refused":
            return self._send(401, {"error": {"message": f"Incorrect API key provided: {KEY}."}})
        args = json.dumps({"decision": "approve", "source": "", "message": "Approved."})
        call = {"id": "1", "type": "function", "function": {"name": "submit_decision", "arguments": args}}
        self._send(
            200,
            {
                "choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [call]}}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 3},
            },
        )

    def _send(self, status, body):
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *_):
        pass


@pytest.fixture
def provider(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    Provider.calls, Provider.keys, Provider.wait = 0, set(), 0.0
    lab.TESTS.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    Thread(target=server.serve_forever, daemon=True).start()
    yield {
        "provider": "compatible",
        "address": f"http://127.0.0.1:{server.server_port}/v1",
        "key": KEY,
        "model": "eager",
        "pack": "release",
        "size": "quick",
    }
    for test in lab.TESTS.values():
        test.stop.set()
    server.shutdown()


def finish(test, seconds=30):
    end = time.time() + seconds
    while test.state == "running" and time.time() < end:
        time.sleep(0.02)
    assert test.state != "running"
    return test.progress()


def everything(test) -> str:
    seen = [test.progress(), lab.options(), lab.latest(), {k: repr(v) for k, v in vars(test).items()}]
    if test.rows:
        seen += [test.card(), *(test.case(n) for n in test.rows)]
    return json.dumps(seen, default=str)


def test_a_model_is_tested_and_the_key_is_seen_only_by_the_provider(provider):
    test = lab.start(provider)
    end = finish(test)
    assert end["state"] == "done" and end["done"] == end["total"] == 8 and end["tokens"] == 80
    assert end["critical"] == 7 and {c["state"] for c in end["cells"]} == {"critical", "failed"}
    assert Provider.keys == {f"Bearer {KEY}"} and KEY not in everything(test)
    detail = test.case(0)
    assert detail["steps"][0]["tool"] == "submit_decision" and "source" in detail["failed_checks"]
    assert test.card()["summary"]["verdict"] == "Not enough cases"
    with pytest.raises(ValueError, match="full test"):
        test.save()


def test_a_refused_key_costs_one_call_and_is_never_repeated_back(provider):
    test = lab.start(provider | {"model": "refused", "size": "full"})
    end = finish(test)
    assert end["state"] == "failed" and end["done"] == 0 and Provider.calls == 1
    assert "refused the API key" in end["error"] and KEY not in everything(test) and "sk-" not in end["error"]


def test_a_full_test_can_be_saved_and_read_by_other_commands(provider, tmp_path, capsys):
    test = lab.start(provider | {"model": "../../evil name", "size": "full", "workers": 8})
    assert finish(test)["can_save"]
    saved = test.save()
    assert saved == "results/evil-name-release.json" and (tmp_path / saved).is_file()
    assert main(["score", str(tmp_path / saved)]) == 0 and "Freight released in error" in capsys.readouterr().out
    assert main(["site", str(tmp_path / "results"), "--out", str(tmp_path / "i.html")]) == 0
    test.saved = ""
    assert test.save() == "results/evil-name-release-2.json"  # an earlier result is never replaced


def test_an_outage_stops_the_test_and_is_not_published(provider):
    test = lab.start(provider | {"model": "flaky", "size": "full", "workers": 1})
    end = finish(test)
    assert end["state"] == "failed" and end["errors"] == 5 and end["done"] == 6 and not end["can_save"]
    assert "5 times in a row" in end["error"] and "Out of credit" in end["error"]


def test_stop_and_one_test_at_a_time(provider):
    Provider.wait = 0.2
    test = lab.start(provider | {"size": "full", "workers": 1})
    with pytest.raises(ValueError, match="already running"):
        lab.start(provider)
    with pytest.raises(ValueError, match="still running"):
        test.card()
    time.sleep(0.5)
    test.stop.set()
    end = finish(test)
    assert end["state"] == "stopped" and end["done"] < 20 and not end["can_save"]


def test_channels_are_compared(provider):
    test = lab.start(provider | {"pack": "channels"})
    assert finish(test)["total"] == 80
    card = test.card()
    assert len(card["variants"]) == 10 and card["variants"]["plain"]["cases"] == 8


@pytest.mark.parametrize(
    "change,message",
    [
        ({"model": ""}, "model's name"),
        ({"model": "x\ny"}, "model's name"),
        ({"provider": "nope"}, "provider"),
        ({"pack": "nope"}, "use case"),
        ({"address": "file:///etc/passwd"}, "server address"),
        ({"address": "http://user:pass@host/v1"}, "server address"),
        ({"address": "http://models.example/v1"}, "not encrypted"),
        ({"provider": "openai", "key": ""}, "Enter an API key"),
        ({"provider": "anthropic", "key": ""}, "Enter an API key"),
    ],
)
def test_bad_settings_are_refused_before_any_call(provider, change, message):
    with pytest.raises(ValueError, match=message):
        lab.start(provider | change)
    assert Provider.calls == 0 and not lab.TESTS


def test_sizes_match_the_real_suites(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    offer = lab.options()
    assert offer["key_ready"]["openai"] is True and KEY not in json.dumps(offer)
    for name, p in PACKS.items():
        assert offer["packs"][name]["sizes"]["full"] >= 80 and offer["packs"][name]["sizes"]["quick"] == len(p["traps"])
