"""The local play server refuses other websites, and pages run only their own scripts."""

from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import pytest

from crashdock import play as local
from crashdock.guard import policy, same_site
from crashdock.site import render

UI = Path(__file__).parents[1] / "ui"


@pytest.fixture
def port():
    server = local.ThreadingHTTPServer(("127.0.0.1", 0), local.Play)
    Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port
    server.shutdown()


def ask(port, path="/", method="GET", body=None, **headers):
    http = HTTPConnection("127.0.0.1", port, timeout=5)
    http.request(method, path, body=body, headers={k.replace("_", "-"): v for k, v in headers.items()})
    reply = http.getresponse()
    return reply.status, dict(reply.getheaders()), reply.read()


def test_another_website_cannot_use_the_local_server(port):
    here = f"127.0.0.1:{port}"
    assert ask(port, Host=here)[0] == 200
    assert ask(port, Host="evil.example")[0] == 403  # a domain name pointed at this machine
    assert ask(port, "/api/desk", "POST", "{}", Host=here, Origin="https://evil.example")[0] == 403
    assert (
        ask(port, "/api/desk", "POST", '{"family":"tender_to_order","trap":"clean"}', Host=here, Origin=f"http://{here}")[0]
        == 201
    )
    assert not same_site("", "", "127.0.0.1") and same_site("[::1]:80", "", "127.0.0.1")


def test_pages_carry_protective_headers(port):
    for path in ("/", "/gate", "/deal", "/board", "/try", "/desk", "/scoreboard"):
        status, headers, _ = ask(port, path)
        rules = headers["Content-Security-Policy"]
        assert status == 200 and "default-src 'none'" in rules and "frame-ancestors 'none'" in rules, path
        assert "unsafe-inline" not in rules.split("style-src")[0] and headers["X-Content-Type-Options"] == "nosniff"


def test_bad_lengths_and_paths_are_refused_and_desks_do_not_pile_up(port, monkeypatch):
    for length in ("-1", "99999999"):
        assert ask(port, "/api/grade", "POST", "{}", Content_Length=length)[0] == 400
    for path in ("/../pyproject.toml", "/..%2fpyproject.toml", "/%2e%2e/%2e%2e/etc/passwd"):
        assert ask(port, path)[0] == 404
    monkeypatch.setattr(local, "MAX_DESKS", 3)
    local.DESKS.clear()
    for _ in range(6):
        ask(port, "/api/desk", "POST", '{"family":"tender_to_order","trap":"clean"}')
    assert len(local.DESKS) == 3


def test_published_pages_name_their_scripts():
    page = render([])
    assert 'http-equiv="Content-Security-Policy"' in page and "'sha256-" in page
    for file in UI.glob("*.html"):
        text = file.read_text(encoding="utf-8")
        assert policy() in text and "<script>" not in text and " onclick=" not in text, file.name
        assert '<html lang="en">' in text and "<main" in text
