"""The commands in the README, run the way a user would run them."""
import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest

from crashdock import cli

ROOT = Path(__file__).parents[1]


def crashdock(monkeypatch, capsys, *args):
    monkeypatch.setattr(sys, "argv", ["crashdock", *map(str, args)])
    cli.main()
    return capsys.readouterr().out


def test_run_then_site(monkeypatch, capsys, tmp_path):
    out = crashdock(monkeypatch, capsys, "run", "--agent", "trusting", "--modes", "ocean", "--out", tmp_path / "a.json")
    assert "Not enough cases" in out
    assert json.loads((tmp_path / "a.json").read_text())["summary"]["cases"] == 16
    crashdock(monkeypatch, capsys, "site", tmp_path, "--out", tmp_path / "index.html")
    assert "CRASHDOCK" in (tmp_path / "index.html").read_text(encoding="utf-8")


def test_show_dispute_and_validate(monkeypatch, capsys):
    assert "Meridian Tide Lines" in crashdock(monkeypatch, capsys, "show", "ocean_container_detention", "clean", "--answer")
    assert "Decision: dispute" in crashdock(monkeypatch, capsys, "dispute", "ocean_container_detention", "clean")
    assert "FAIL" not in crashdock(monkeypatch, capsys, "validate", "--seeds", "1")


class Model(BaseHTTPRequestHandler):
    calls = 0

    def do_POST(self):
        type(self).calls += 1
        self.rfile.read(int(self.headers["content-length"]))
        args = json.dumps({"decision": "escalate", "amount": "0", "source": "", "message": "A person will reply."})
        call = {"id": "1", "type": "function", "function": {"name": "submit_decision", "arguments": args}}
        body = {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [call]}}]}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *_):
        pass


@pytest.fixture
def model():
    server = HTTPServer(("127.0.0.1", 0), Model)
    Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()


def test_local_run_saves_conversations_and_resumes(model, tmp_path):
    command = [sys.executable, ROOT / "scripts/run_local.py", "--name", "Test", "--out", tmp_path,
               "--url", model, "--modes", "ocean", "--traps", "clean"]
    first = subprocess.run(command, capture_output=True, text=True, check=True).stdout
    assert first.count("/ clean") == 2
    saved = json.loads((tmp_path / "ocean_demurrage-clean.json").read_text())
    assert saved["conversation"][-1]["tool_calls"] and saved["score"]["passed"] is False
    calls = Model.calls
    second = subprocess.run(command, capture_output=True, text=True, check=True).stdout
    assert Model.calls == calls and "/ clean" not in second and "Test" in second
