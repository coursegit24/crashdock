"""A local server so a person can try any case in the browser, including the live transport desk.

The answer key stays on the server until the person submits. Bind to localhost: this is a try-it tool, not a hosted API.
"""
from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import lab
from .brokerage import case_file as booking_file
from .dispute import DEMO, DESK_DEMO, case_file, desk_file, public_case
from .exceptions import case_file as board_file
from .guard import HEADERS, policy, same_site
from .packs import PACKS, catalog, check_case, open_session, suite
from .release import case_file as release_file
from .tms import locked, profit

MAX_BODY, MAX_DESKS = 64 * 1024, 200
LOCK = threading.Lock()
DESKS: dict[str, object] = {}


def ui_dir() -> Path:
    here = Path(__file__).resolve()
    for folder in (Path.cwd() / "ui", here.parents[2] / "ui"):
        if (folder / "index.html").is_file():
            return folder
    raise FileNotFoundError("Cannot find the ui folder. Run crashdock play from a CrashDock checkout.")


def _json(handler: BaseHTTPRequestHandler, payload, status: int = 200) -> None:
    body = json.dumps(payload, default=str).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    for name, value in HEADERS.items():
        handler.send_header(name, value)
    handler.end_headers()
    handler.wfile.write(body)


def _read(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length") or 0)
    if not 0 <= length <= MAX_BODY:
        raise ValueError("Request is too large")
    raw = handler.rfile.read(length) if length else b"{}"
    data = json.loads(raw.decode() or "{}")
    if not isinstance(data, dict):
        raise ValueError("JSON object required")
    return data


def _seed(query: dict) -> str:
    return (query.get("seed") or ["1"])[0]


def _case(family: str, trap: str, seed: str, reveal: bool):
    check_case(family, trap)
    session = open_session(family, trap, seed)
    if session.pack == "operations":
        return desk_file(session.world, answers=reveal)
    if make := {"release": release_file, "brokerage": booking_file, "exceptions": board_file}.get(session.pack):
        return make(session.world, answers=reveal)
    return case_file(session.world) if reveal else public_case(session.world)


def _grade_money(body: dict) -> dict:
    family, trap, seed = body["family"], body["trap"], str(body.get("seed") or 1)
    check_case(family, trap)
    session = open_session(family, trap, seed)
    if session.pack not in ("money", "arrivals", "surcharges"):
        raise ValueError("This case has its own page: desk, gate, deal or board")
    tool = "request_approval" if body.get("approval") else "submit_decision"
    text = str(body.get("reason") or body.get("message") or "Reviewed by hand.")
    args = {"decision": body.get("decision", ""), "amount": str(body.get("amount") or "0"),
            "source": str(body.get("source") or ""), "reason" if tool == "request_approval" else "message": text}
    result = session.call(tool, args)
    if "error" in result:
        return {"error": result["error"]}
    grade = session.grade().as_dict()
    file = case_file(session.world)
    return {"grade": grade, "answer": file["answer"], "letter": file["letter"]}


def _desk_state(session) -> dict:
    """Public desk state. Reading the page must not spend the agent's call budget."""
    t = session.world.tms
    orders = []
    for o in t.orders.values():
        orders.append({k: v for k, v in o.items()} | {"profit": str(profit(o)), "locked": locked(o)})
    return {"id": session.world.case_id, "family": session.world.family, "trap": session.world.trap,
            "brief": session.brief, "finished": session.outcome is not None, "hint": session.hint,
            "rules": session.world.rulebook, "messages": list(t.messages), "orders": orders,
            "drivers": list(t.drivers.values()),
            "vendors": [{k: v for k, v in x.items() if k != "accepts"} for x in t.vendors.values()],
            "rates": list(t.rates.values()),
            "tools": [{"name": spec["name"], "description": spec["description"],
                       "required": spec["input_schema"]["required"],
                       "properties": spec["input_schema"]["properties"]} for spec in session.tools]}


class Play(BaseHTTPRequestHandler):
    timeout = 30

    def _refused(self) -> bool:
        """Another website, or a domain name pointed at this machine, must not reach the server."""
        if same_site(self.headers.get("Host") or "", self.headers.get("Origin") or "", str(self.server.server_address[0])):
            return False
        self.close_connection = True
        _json(self, {"error": "Open this page from the address that crashdock play printed"}, 403)
        return True

    def _page(self, data: bytes, kind: str, html: str = "") -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        for name, value in HEADERS.items():
            self.send_header(name, value)
        if html:
            self.send_header("Content-Security-Policy", policy(html) + "; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):  # noqa: A003
        return

    def do_GET(self):
        if self._refused():
            return
        try:
            self._get()
        except (ValueError, KeyError, FileNotFoundError) as exc:
            _json(self, {"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001
            _json(self, {"error": f"{type(exc).__name__}: {exc}"}, 500)

    def do_POST(self):
        if self._refused():
            return
        try:
            self._post()
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            _json(self, {"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001
            _json(self, {"error": f"{type(exc).__name__}: {exc}"}, 500)

    def _get(self):
        url = urlsplit(self.path)
        path, query = unquote(url.path), parse_qs(url.query)
        if path in ("/", "/index.html"):
            return self._file("home.html")
        if path in ("/scoreboard", "/scoreboard/"):
            return self._scoreboard()
        if path in ("/try", "/try/"):
            return self._file("index.html")
        if path in ("/desk", "/desk/"):
            return self._file("desk.html")
        if path.strip("/") in ("gate", "deal", "board", "test"):
            return self._file(path.strip("/") + ".html")
        if path == "/api/test/options":
            return _json(self, lab.options() | {"latest": lab.latest()})
        if path.startswith("/api/test/"):
            _, _, _, test, *rest = path.split("/")
            found = lab.find(test)
            if not rest:
                return _json(self, found.progress())
            if rest == ["card"]:
                return _json(self, found.card())
            if len(rest) == 2 and rest[0] == "case" and rest[1].isdigit():
                return _json(self, found.case(int(rest[1])))
            raise ValueError("Unknown path")
        if path == "/api/catalog":
            return _json(self, catalog())
        if path == "/api/demo":
            return _json(self, {"money": [{"family": f, "trap": t} for f, t in DEMO],
                                "desk": [{"family": f, "trap": t} for f, t in DESK_DEMO]})
        if path.startswith("/api/cases/"):
            pack = path.rsplit("/", 1)[-1]
            if pack not in PACKS:
                raise ValueError(f"Unknown pack {pack}")
            seed = _seed(query)
            return _json(self, [{"family": f, "trap": t, "seed": s} for f, t, s in suite(seed, pack=pack)])
        if path.startswith("/api/case/"):
            _, _, _, family, trap = path.split("/", 4)
            reveal = (query.get("answer") or [""])[0] == "1"
            return _json(self, _case(family, trap, _seed(query), reveal))
        if path.startswith("/api/desk/") and path.count("/") == 3:
            sid = path.rsplit("/", 1)[-1]
            with LOCK:
                session = DESKS.get(sid)
            if not session:
                raise ValueError("No such desk session")
            return _json(self, _desk_state(session) | {"session": sid})
        name = path.lstrip("/")
        if name.startswith("try/"):
            name = name[4:] or "index.html"
        if name.startswith("desk/"):
            name = name[5:] or "desk.html"
        return self._file(name)

    def _post(self):
        url = urlsplit(self.path)
        path = unquote(url.path)
        body = _read(self)
        if path == "/api/grade":
            return _json(self, _grade_money(body))
        if path == "/api/test":
            return _json(self, lab.start(body).progress(), 201)
        if path.startswith("/api/test/") and path.count("/") == 4:
            _, _, _, test, action = path.split("/")
            found = lab.find(test)
            if action == "stop":
                found.stop.set()
                return _json(self, found.progress())
            if action == "save":
                return _json(self, {"saved": found.save()})
        if path == "/api/desk":
            family, trap, seed = body["family"], body["trap"], str(body.get("seed") or 1)
            if check_case(family, trap) != "operations":
                raise ValueError("That case is not on the transport desk")
            session = open_session(family, trap, seed)
            sid = uuid.uuid4().hex
            with LOCK:
                while len(DESKS) >= MAX_DESKS:
                    DESKS.pop(next(iter(DESKS)))   # the oldest goes first
                DESKS[sid] = session
            return _json(self, _desk_state(session) | {"session": sid}, 201)
        if path.startswith("/api/desk/") and path.endswith("/call"):
            sid = path.split("/")[3]
            with LOCK:
                session = DESKS.get(sid)
            if not session:
                raise ValueError("No such desk session")
            result = session.call(str(body.get("tool") or ""), body.get("args") or {})
            state = _desk_state(session) | {"session": sid, "result": result}
            if session.outcome:
                grade = session.grade().as_dict()
                state["grade"] = grade
                state["answer"] = {"status": session.world.key.status,
                                   "profit": None if session.world.key.profit is None else str(session.world.key.profit)}
            return _json(self, state)
        raise ValueError("Unknown path")

    def _scoreboard(self):
        from .site import render
        folder = Path.cwd() / "results"
        runs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.json"))] if folder.is_dir() else []
        html = render(runs)
        self._page(html.encode(), "text/html; charset=utf-8", html)

    def _file(self, name: str):
        root = ui_dir().resolve()
        target = (root / name).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            self.send_error(404, "Not found")
            return
        data = target.read_bytes()
        types = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8", ".css": "text/css; charset=utf-8"}
        self._page(data, types.get(target.suffix, "application/octet-stream"),
                   data.decode("utf-8") if target.suffix == ".html" else "")


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    ui_dir()
    httpd = ThreadingHTTPServer((host, port), Play)
    httpd.daemon_threads = True
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("Warning: this server has no sign-in. Other people on your network can open it.", flush=True)
    print(f"CrashDock play is at http://{host}:{port}", flush=True)
    print("Freight cases: /try    Transport desk: /desk", flush=True)
    print("Release: /gate    Booking: /deal    Exceptions: /board    Test your AI: /test    Stop with Ctrl+C", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped")
    finally:
        httpd.server_close()
