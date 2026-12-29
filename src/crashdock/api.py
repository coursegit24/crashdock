"""Hosted service. Stateless, so any number of copies can run behind a load balancer."""
import json
import os
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout
from pydantic import BaseModel, Field

from . import __version__, guard, site, store, webhooks
from .packs import PACKS

MAX_BODY = 64 * 1024


class NewRun(BaseModel):
    agent: str = Field(min_length=1, max_length=80, pattern=r"^[\w .:/+-]+$")
    suite: Literal["public", "private"] = "public"
    pack: Literal["money", "operations", "arrivals", "release", "surcharges", "brokerage", "exceptions"] = "money"
    modes: list[str] | None = Field(default=None, min_length=1, max_length=10)
    listed: bool = Field(default=False, description="Show a full private run on the public leaderboard")
    webhook_url: str | None = Field(default=None, max_length=500)


class ToolCall(BaseModel):
    args: dict = Field(default_factory=dict)


def storable(args: dict) -> bool:
    """Postgres rejects NUL characters and broken Unicode, so refuse them here with a clear message."""
    text = json.dumps(args, ensure_ascii=False)
    return "\\u0000" not in text and not any("\ud800" <= ch <= "\udfff" for ch in text)


class BodyLimit:
    """Stops oversized requests while they stream, so a false length header does not help."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size, chunks, more = 0, [], True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunks.append(message.get("body", b""))
            size, more = size + len(chunks[-1]), message.get("more_body", False)
            if size > MAX_BODY:
                return await JSONResponse({"detail": "Request is too large"}, 413)(scope, receive, send)
        body, sent = b"".join(chunks), False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await self.app(scope, replay, send)


def create_app(url: str | None = None) -> FastAPI:
    # An empty address makes psycopg use PGHOST, PGUSER and PGPASSWORD.
    url = os.getenv("DATABASE_URL", "") if url is None else url
    pool = ConnectionPool(url, min_size=1, max_size=int(os.getenv("DB_POOL") or 10), open=False, timeout=10,
                          check=ConnectionPool.check_connection, kwargs={"row_factory": dict_row})

    @asynccontextmanager
    async def lifespan(_):
        pool.open()
        yield
        pool.close()

    app = FastAPI(title="CrashDock", version=__version__, lifespan=lifespan)
    app.add_middleware(BodyLimit)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        reply = await call_next(request)
        for name, value in guard.HEADERS.items():
            reply.headers.setdefault(name, value)
        if request.url.path.startswith("/api/"):
            reply.headers.setdefault("Cache-Control", "no-store")   # answers and keys must not stay in a shared cache
        return reply

    def db():
        with pool.connection() as c:
            yield c

    Db = Annotated[psycopg.Connection, Depends(db, scope="function")]  # commit before the reply is sent

    def key(c: Db, x_api_key: Annotated[str, Header()] = "") -> dict:
        found = store.find_key(c, x_api_key) if x_api_key else None
        if not found:
            raise HTTPException(401, "Invalid API key")
        return found

    Key = Annotated[dict, Depends(key)]

    @app.exception_handler(store.NotFound)
    def missing(_: Request, exc):
        return JSONResponse({"detail": str(exc)}, 404)

    @app.exception_handler(store.Limit)
    def limited(_: Request, exc):
        return JSONResponse({"detail": str(exc)}, 429)

    @app.exception_handler(PoolTimeout)
    def busy(_: Request, exc):
        return JSONResponse({"detail": "Busy, please retry"}, 503, {"Retry-After": "2"})

    @app.get("/health")
    def health(c: Db):
        c.execute("SELECT 1 FROM schema_migrations LIMIT 1")
        return {"status": "ok", "version": __version__}

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def home(c: Db):
        return site.render([], store.leaderboard(c))

    @app.get("/api/tools")
    def tools(pack: Literal["money", "operations", "arrivals", "release", "surcharges", "brokerage", "exceptions"] = "money"):
        return PACKS[pack]["tools"]

    @app.get("/api/leaderboard")
    def leaderboard(c: Db):
        return store.leaderboard(c)

    @app.post("/api/runs", status_code=201)
    def create(body: NewRun, c: Db, k: Key):
        if body.webhook_url and not webhooks.allowed(body.webhook_url):
            raise HTTPException(422, "This webhook host is not allowed. Ask the operator to add it")
        if body.webhook_url and body.pack not in ("money", "arrivals", "surcharges"):
            raise HTTPException(422, "Webhooks work only with tracks that receive carrier events: money, arrivals and surcharges")
        if bad := set(body.modes or []) - set(PACKS[body.pack]["families"].values()):
            raise HTTPException(422, f"Not in the {body.pack} pack: {', '.join(sorted(bad))}")
        return store.create_run(c, k["id"], body.agent, body.suite, body.modes, body.listed, body.webhook_url, body.pack)

    @app.get("/api/runs/{run_id}")
    def run(run_id: UUID, c: Db, k: Key):
        return store.scorecard(c, k["id"], run_id)

    @app.post("/api/runs/{run_id}/close")
    def close(run_id: UUID, c: Db, k: Key):
        return store.close_run(c, k["id"], run_id)

    @app.get("/api/sessions/{session_id}")
    def session(session_id: UUID, c: Db, k: Key):
        return store.brief(c, k["id"], session_id)

    @app.post("/api/sessions/{session_id}/tools/{tool}")
    def call(session_id: UUID, tool: str, body: ToolCall, c: Db, k: Key):
        if not storable(body.args):
            raise HTTPException(422, "Arguments contain characters that cannot be stored")
        return store.call_tool(c, k["id"], session_id, tool, body.args)

    return app
