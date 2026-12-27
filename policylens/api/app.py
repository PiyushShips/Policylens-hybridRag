"""The web addresses, and who may call them."""

import ipaddress
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.datastructures import Headers
from starlette.middleware.cors import CORSMiddleware

from policylens.api.package import PackageProblem, load
from policylens.api.service import SECONDS, Service
from policylens.api.settings import Settings
from policylens.api.usage import Refused, Store

MOST_BYTES = 8_192  # room for 500 characters written in the longest way JSON allows
STATUS = {"question_length": 422, "at_once": 503}  # every other limit is 429
log = logging.getLogger("policylens.api")


class ApprovedOnly:
    """Turns away pages from any other web address before anything else happens.

    Browsers always say which page is asking. Programs don't have to, so this protects
    visitors' browsers, and the usage limits do the rest.
    """

    def __init__(self, app, allowed: tuple[str, ...]):
        self.app, self.allowed = app, allowed

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            origin = Headers(scope=scope).get("origin")
            if origin is not None and origin not in self.allowed:
                reply = problem(403, "not_allowed", "This web page isn't allowed to use PolicyLens.")
                return await reply(scope, receive, send)
        await self.app(scope, receive, send)


def problem(status: int, code: str, message: str, retry_after: int | None = None) -> JSONResponse:
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else None
    return JSONResponse({"code": code, "message": message, "retry_after": retry_after}, status, headers)


def not_ready() -> JSONResponse:
    return problem(503, "not_ready", "PolicyLens isn't ready. Please try again in a few minutes.")


def visitor_of(request: Request, trusted_proxies: int) -> str:
    """The visitor's network address.

    Each server that passes a request on adds the address it came from at the end of
    X-Forwarded-For. Anything before what our own host's servers added can be made up.
    """
    passed_on = ",".join(request.headers.getlist("x-forwarded-for")).split(",") if trusted_proxies else []
    chain = [one.strip() for one in passed_on if one.strip()] + [request.client.host if request.client else "unknown"]
    text = chain[-min(trusted_proxies + 1, len(chain))]
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return text[:64]
    if address.version == 4:
        return str(address)
    if address.ipv4_mapped:
        return str(address.ipv4_mapped)
    # One home or phone gets a whole block of these, so the block counts as one visitor.
    return str(ipaddress.ip_network((address, 64), strict=False))


async def read_question(request: Request) -> str | None:
    """The question, or None if the request isn't in the right form. Never reads more than it needs."""
    body = b""
    async for piece in request.stream():
        body += piece
        if len(body) > MOST_BYTES:
            return None
    try:
        question = json.loads(body)["question"]
        question.encode("utf-8")  # half of an emoji is valid JSON, but can't be sent on
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
        return None
    return question


def as_text(event: str, details: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(details, ensure_ascii=False)}\n\n"


def create_app(
    settings: Settings,
    store: Store | None = None,
    http_client=None,
    seconds: float = SECONDS,
    clock: Callable[[], float] = time.time,
    wait: Callable[[float], None] = time.sleep,
) -> FastAPI:
    """The arguments after `settings` are for tests, and for a host that needs a shared store."""

    @asynccontextmanager
    async def open_data(app: FastAPI):
        data = app.state.service = None
        try:
            data = load(settings.data)
            app.state.service = Service(data, settings, store, http_client, seconds, clock, wait)
        except PackageProblem as error:
            log.error("not ready: %s", error)
        try:
            yield
        finally:
            app.state.service = None
            if data:
                data.close()

    app = FastAPI(lifespan=open_data, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        CORSMiddleware, allow_origins=list(settings.allowed_origins), allow_methods=["GET", "POST"], allow_headers=["Content-Type"]
    )
    app.add_middleware(ApprovedOnly, allowed=settings.allowed_origins)

    @app.get("/api/health")
    async def health() -> Response:
        """Free, and never counted. The data was checked when the app started; the log says what was wrong."""
        ready = app.state.service is not None
        return JSONResponse({"status": "ready" if ready else "not ready"}, 200 if ready else 503, {"Cache-Control": "no-store"})

    @app.get("/api/sources/{chunk_id}")
    async def source(chunk_id: str) -> Response:
        """The section behind a citation, exactly as it is in the chunk file."""
        service: Service | None = app.state.service
        if service is None:
            return not_ready()
        chunk = service.source(chunk_id)
        return JSONResponse(chunk) if chunk else problem(404, "not_found", "That section isn't in these policies.")

    @app.post("/api/ask")
    async def ask(request: Request) -> Response:
        question = await read_question(request)
        if question is None:
            most = settings.limits.question_characters
            return problem(422, "bad_request", f"Please send one question of up to {most} characters.")
        service: Service | None = app.state.service
        if service is None:
            return not_ready()
        try:
            events = service.ask(visitor_of(request, settings.trusted_proxies), question)
        except Refused as refusal:
            return problem(STATUS.get(refusal.limit, 429), refusal.limit, str(refusal), refusal.retry_after)

        async def written() -> AsyncIterator[str]:
            try:
                async for name, details in events:
                    yield as_text(name, details)
            finally:
                await events.aclose()

        # The second header asks servers in between not to hold the pieces back.
        headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        return StreamingResponse(written(), media_type="text/event-stream", headers=headers)

    return app
