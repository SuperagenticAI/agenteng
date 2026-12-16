"""Combined read-only HTTP, hosted MCP 2026-07-28 and A2A 1.0 application."""

import asyncio
import json
import logging
import time
from collections import OrderedDict, deque
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, Query
from fastapi import Path as PathParameter
from fastapi import Request as HTTPRequest
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import HTMLResponse, JSONResponse, Response

from . import __version__
from .a2a import CARD_PATHS, A2ALiveMiddleware, add_a2a, card_media_type, live_enabled
from .acp_server import (
    ACP_CONNECTION_HEADER,
    ACP_SESSION_HEADER,
    create_acp_http_server,
    mount_acp_http,
)
from .auth import bearer
from .discovery import featured_events, html_page, llms_text
from .mcp import create_mcp, create_mcp_http_app, publish_catalogue_updates
from .models import Request, Result
from .server_card import (
    AI_CATALOG_MEDIA_TYPE,
    SERVER_CARD_MEDIA_TYPE,
    ai_catalog,
    negotiated_media_type,
    server_card,
    server_card_enabled,
)
from .service import Service
from .tool_directory import DisciplineID, ToolKind
from .tool_pages import tool_page

logger = logging.getLogger("agenteng.server")


def _client_key(scope) -> str:
    """Derive a per-client rate-limit bucket key without storing PII."""
    for name, value in scope.get("headers") or ():
        if name == b"x-forwarded-for":
            first = value.decode("latin-1", errors="ignore").split(",")[0].strip()
            if first:
                return first
    client = scope.get("client")
    if client and client[0]:
        return str(client[0])
    return "local"


class LimitsMiddleware:
    """Bound body size, per-client rate and global process rate before protocol parsing."""

    def __init__(
        self,
        app,
        per_minute: int = 1200,
        max_body: int = 65536,
        per_client_per_minute: int = 120,
        max_tracked_clients: int = 4096,
    ):
        self.app = app
        self.per_minute = per_minute
        self.max_body = max_body
        self.per_client_per_minute = min(per_client_per_minute, per_minute)
        self.max_tracked_clients = max_tracked_clients
        self.seen: deque[float] = deque()
        self.by_client: OrderedDict[str, deque[float]] = OrderedDict()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            return await self.app(scope, receive, send)
        now = time.monotonic()
        cutoff = now - 60
        while self.seen and self.seen[0] < cutoff:
            self.seen.popleft()
        if len(self.seen) >= self.per_minute:
            return await JSONResponse(
                {"error": "Request rate limit exceeded"},
                status_code=429,
                headers={"Retry-After": "60"},
            )(scope, receive, send)

        key = _client_key(scope)
        bucket = self.by_client.get(key)
        if bucket is None:
            if len(self.by_client) >= self.max_tracked_clients:
                self.by_client.popitem(last=False)
            bucket = deque()
            self.by_client[key] = bucket
        else:
            self.by_client.move_to_end(key)
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.per_client_per_minute:
            return await JSONResponse(
                {"error": "Client request rate limit exceeded"},
                status_code=429,
                headers={"Retry-After": "60"},
            )(scope, receive, send)

        self.seen.append(now)
        bucket.append(now)

        # Buffer bounded requests once; do not rely on an untrusted Content-Length.
        messages, size = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            size += len(message.get("body", b""))
            if size > self.max_body:
                return await JSONResponse({"error": "Request body too large"}, status_code=413)(
                    scope, receive, send
                )
            messages.append(message)
            if not message.get("more_body", False):
                break

        async def replay():
            return messages.pop(0) if messages else await receive()

        return await self.app(scope, replay, send)


class McpSlashMiddleware:
    """Serve `/mcp` directly without 307 redirects, and route POST `/` on `mcp.*` hosts to MCP."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope.get("path")
            if path == "/mcp":
                scope = dict(scope)
                scope["path"] = "/mcp/"
                if scope.get("raw_path") == b"/mcp":
                    scope["raw_path"] = b"/mcp/"
            elif path == "/" and scope.get("method") in {"GET", "POST", "DELETE"}:
                host = ""
                for name, value in scope.get("headers") or ():
                    if name == b"host":
                        host = value.decode("latin-1", errors="ignore").split(":")[0].lower()
                        break
                if host.startswith("mcp.") and scope.get("method") in {"POST", "DELETE"}:
                    scope = dict(scope)
                    scope["path"] = "/mcp/"
                    scope["raw_path"] = b"/mcp/"
                elif host.startswith("acp.") and (
                    scope.get("method") in {"POST", "DELETE"}
                    or any(
                        n == b"accept" and b"text/event-stream" in v.lower()
                        for n, v in (scope.get("headers") or ())
                    )
                ):
                    scope = dict(scope)
                    scope["path"] = "/acp"
                    scope["raw_path"] = b"/acp"
        return await self.app(scope, receive, send)


def create_app(service: Service | None = None):
    service = service or Service()
    mcp = create_mcp(service)
    mcp_http_app = create_mcp_http_app(mcp, service)
    acp_server = create_acp_http_server(service)

    @asynccontextmanager
    async def lifespan(app):
        refresh_task: asyncio.Task | None = None

        async def _refresh_loop():
            while True:
                await asyncio.sleep(service.settings.catalogue_refresh_seconds)
                if await service.refresh_catalogue_from_url():
                    await publish_catalogue_updates(mcp)
                    logger.info(
                        json.dumps(
                            {
                                "event": "catalogue_reloaded",
                                "version": service.catalogue.version,
                                "published_at": service.catalogue.published_at.isoformat(),
                            }
                        )
                    )

        async with mcp.session_manager.run():
            if service.settings.catalogue_url:
                refresh_task = asyncio.create_task(_refresh_loop())
            try:
                yield
            finally:
                if refresh_task is not None:
                    refresh_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await refresh_task
                await acp_server.close()

    app = FastAPI(title="Agent Engineering HQ", version=__version__, lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # FastAPI's default errors repeat input values, including personal text pasted into a public request.
        return JSONResponse(
            {"error": "Invalid AgentEng request; check the published schema."}, status_code=422
        )

    a2a_live = live_enabled()
    if a2a_live:
        # Innermost, so body size, rate, host and origin limits apply first (A2A 1.1 RC preview).
        app.add_middleware(A2ALiveMiddleware, service=service)
    app.add_middleware(McpSlashMiddleware)
    app.add_middleware(LimitsMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(service.settings.allowed_origins),
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "Authorization",
            "A2A-Version",
            "A2A-Extensions",
            "MCP-Protocol-Version",
            "MCP-Session-Id",
            "Mcp-Method",
            "Mcp-Name",
            ACP_CONNECTION_HEADER,
            ACP_SESSION_HEADER,
        ],
        expose_headers=[
            "A2A-Version",
            "MCP-Session-Id",
            "MCP-Protocol-Version",
            ACP_CONNECTION_HEADER,
            ACP_SESSION_HEADER,
        ],
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=[
            urlsplit(service.settings.public_url).hostname,
            *service.settings.extra_allowed_hosts,
            "localhost",
            "127.0.0.1",
            "[::1]",
        ],
    )

    @app.middleware("http")
    async def origin_and_telemetry(request: HTTPRequest, call_next):
        origin = request.headers.get("origin")
        if origin and origin not in service.settings.allowed_origins:
            return JSONResponse({"error": "Origin not allowed"}, status_code=403)
        started = time.perf_counter()
        response = await call_next(request)
        if request.url.path in {
            "/.well-known/agent-card.json",
            "/.well-known/agent.json",
            "/.well-known/mcp.json",
            "/.well-known/acp.json",
        }:
            response.headers["Cache-Control"] = "public, max-age=300"
            if request.url.path in CARD_PATHS:
                # A2A 1.1 RC section 8.1: the card media type is negotiated, so caches must vary.
                response.headers["Vary"] = "Accept"
                if response.status_code == 200 and request.method in {"GET", "HEAD"}:
                    response.headers["Content-Type"] = card_media_type(
                        request.headers.get("accept")
                    )
        elif request.method == "POST":
            response.headers["Cache-Control"] = "no-store"
        if (
            request.url.path.startswith("/mcp")
            or request.url.path.startswith("/acp")
            or request.url.path.startswith("/a2a")
            or request.url.path == "/v1/query"
            or (request.url.path == "/" and request.method == "POST")
        ):
            logger.info(
                json.dumps(
                    {
                        "event": "api_request",
                        "path": request.url.path,
                        "method": request.method,
                        "status": response.status_code,
                        "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                        "a2a_version": request.headers.get("a2a-version"),
                        "mcp_method": request.headers.get("mcp-method"),
                        "mcp_name": request.headers.get("mcp-name"),
                        "protocol_version": request.headers.get("mcp-protocol-version"),
                    }
                )
            )
        return response

    @app.get("/", include_in_schema=False)
    async def landing():
        return HTMLResponse(html_page(service))

    @app.get("/.well-known/mcp.json", include_in_schema=False)
    async def mcp_discovery():
        base = service.settings.public_url.rstrip("/")
        return JSONResponse(
            {
                "name": "Agent Engineering HQ",
                "version": __version__,
                "description": (
                    "Official read-only MCP server for Agent Engineering conferences "
                    "(London 2027 Builders Edition, San Francisco 2027), live updates, "
                    "17 disciplines and 456+ curated agent tools."
                ),
                "website": "https://agentengineering.world",
                "endpoints": {
                    "streamable_http": f"{base}/mcp/",
                    "streamable_http_no_slash": f"{base}/mcp",
                },
                "authentication": {"type": "none", "read_only": True},
                "capabilities": {
                    "tools": True,
                    "resources": True,
                    "prompts": True,
                    "subscriptions": True,
                },
                "catalogue_version": service.catalogue.version,
                "published_at": service.catalogue.published_at.isoformat(),
                **({"server_card": f"{base}/mcp/server-card"} if server_card_enabled() else {}),
            },
            headers={"Cache-Control": "public, max-age=300"},
        )

    mcp_server_card = server_card_enabled()
    if mcp_server_card:
        # MCP Server Cards (beta extension, opt-in): GET <streamable-http-url>/server-card.
        def _card_response(payload: dict, accept: str | None, specific: str) -> JSONResponse:
            return JSONResponse(
                payload,
                media_type=negotiated_media_type(accept, specific),
                headers={"Cache-Control": "public, max-age=300", "Vary": "Accept"},
            )

        @app.get("/mcp/server-card", include_in_schema=False)
        async def mcp_server_card_route(request: HTTPRequest):
            base = service.settings.public_url.rstrip("/")
            return _card_response(
                server_card(mcp, f"{base}/mcp"),
                request.headers.get("accept"),
                SERVER_CARD_MEDIA_TYPE,
            )

        @app.get("/server-card", include_in_schema=False)
        async def mcp_host_server_card(request: HTTPRequest):
            # On the mcp.* host the Streamable HTTP endpoint is the origin root.
            host = (request.headers.get("host") or "").split(":")[0].lower()
            if not host.startswith("mcp."):
                return JSONResponse({"error": "Not found"}, status_code=404)
            return _card_response(
                server_card(mcp, f"https://{host}"),
                request.headers.get("accept"),
                SERVER_CARD_MEDIA_TYPE,
            )

        @app.get("/.well-known/ai-catalog.json", include_in_schema=False)
        async def ai_catalog_route(request: HTTPRequest):
            base = service.settings.public_url.rstrip("/")
            return _card_response(
                ai_catalog(f"{base}/mcp/server-card"),
                request.headers.get("accept"),
                AI_CATALOG_MEDIA_TYPE,
            )

    @app.get("/.well-known/acp.json", include_in_schema=False)
    async def acp_discovery():
        base = service.settings.public_url.rstrip("/")
        return JSONResponse(
            {
                "name": "Agent Engineering HQ",
                "version": __version__,
                "protocol": "ACP/1",
                "description": (
                    "Official read-only ACP 1.1 agent for Agent Engineering conferences "
                    "(London 2027 Builders Edition, San Francisco 2027), live updates, "
                    "17 disciplines and 456+ curated agent tools."
                ),
                "website": "https://agentengineering.world",
                "endpoints": {
                    "streamable_http": "https://acp.agentengineering.world",
                    "streamable_http_path": "https://acp.agentengineering.world/acp",
                    "streamable_http_alias": f"{base}/acp",
                },
                "stdio": {"command": "agenteng", "args": ["acp"]},
                "authentication": {"type": "none", "read_only": True},
                "commands": [
                    "/london-2027",
                    "/updates",
                    "/speakers",
                    "/tickets",
                    "/disciplines",
                    "/learn <discipline>",
                    "/tools <query>",
                    "/verify",
                    "/help",
                ],
            },
            headers={"Cache-Control": "public, max-age=300"},
        )

    @app.get("/events/{event_id}", include_in_schema=False)
    async def event_page(event_id: str):
        event = service.events.get(event_id)
        if not event:
            return Response("Published event not found", status_code=404)
        return HTMLResponse(html_page(service, event))

    @app.get("/events.json")
    async def event_feed():
        return service.lookup(Request(operation="discover"))

    @app.get("/tools", include_in_schema=False)
    async def tools_page(
        discipline: DisciplineID | None = None,
        kind: ToolKind | None = None,
        category: Annotated[str | None, Query(min_length=1, max_length=160)] = None,
        query: Annotated[str, Query(max_length=4000)] = "",
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=10000)] = 0,
        tool_status: Literal["listed", "hold", "deprecated", "all"] = "listed",
    ):
        payload = Request(
            operation="tools",
            discipline=discipline,
            kind=kind,
            category=category,
            query=query,
            limit=limit,
            offset=offset,
            tool_status=tool_status,
        )
        return HTMLResponse(tool_page(service, service.lookup(payload), payload))

    @app.get("/tools/{tool_id}", include_in_schema=False)
    async def tool_detail(tool_id: Annotated[str, PathParameter(min_length=1, max_length=128)]):
        payload = Request(operation="tool", tool_id=tool_id)
        result = service.lookup(payload)
        if result.status != "ok":
            return Response("Tool not found", status_code=404)
        return HTMLResponse(tool_page(service, result, payload))

    @app.get("/tools.json")
    async def tool_feed():
        return JSONResponse(
            service.tool_directory.model_dump(mode="json"),
            headers={
                "ETag": 'W/"' + service.tool_directory.version + '"',
                "Cache-Control": "public, max-age=300",
            },
        )

    @app.get("/llms.txt", include_in_schema=False)
    async def llms():
        return Response(llms_text(service), media_type="text/plain")

    @app.get("/robots.txt", include_in_schema=False)
    async def robots():
        return Response(
            "User-agent: *\nAllow: /\nDisallow: /a2a/\nDisallow: /mcp/\nDisallow: /v1/\n"
            f"Sitemap: {service.settings.public_url}/sitemap.xml\n",
            media_type="text/plain",
        )

    @app.get("/sitemap.xml", include_in_schema=False)
    async def sitemap():
        from xml.sax.saxutils import escape

        urls = [
            service.settings.public_url + "/",
            service.settings.public_url + "/tools",
            *[service.settings.public_url + "/events/" + e.id for e in featured_events(service)],
            *[
                service.settings.public_url + "/tools/" + t.id
                for t in service.tool_directory.tools
                if t.status == "listed"
            ],
        ]
        body = '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        body += "".join(f"<url><loc>{escape(url)}</loc></url>" for url in urls) + "</urlset>"
        return Response(body, media_type="application/xml")

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "version": __version__,
            "catalogue_version": service.catalogue.version,
            "published_at": service.catalogue.published_at,
            "stale": service.result("").stale,
            "default_engine": "lookup",
            "chat_enabled": service.settings.enable_chat,
            "standard_enabled": service.settings.enable_standard,
            "rlm_enabled": service.settings.enable_rlm,
            "private_intake_enabled": False,
            "tool_directory_version": service.tool_directory.version,
            "tool_listing_count": len(service.tool_directory.tools),
            "live_sync_enabled": bool(service.settings.catalogue_url),
            "acp_enabled": True,
            "a2a_protocol_version": "1.0",
            "a2a_bindings": ["JSONRPC", "HTTP+JSON"],
            "a2a_live_preview": a2a_live,
        }

    @app.get("/catalogue.json")
    async def catalogue():
        return JSONResponse(
            service.catalogue.model_dump(mode="json"),
            headers={
                "ETag": '"' + service.catalogue.source_hash + '"',
                "Cache-Control": "public, max-age=300",
            },
        )

    @app.get("/install.sh", include_in_schema=False)
    async def installer():
        return Response(
            Path(__file__).with_name("data").joinpath("install.sh").read_text(),
            media_type="text/plain",
            headers={"Cache-Control": "public, max-age=300"},
        )

    @app.post("/v1/query", response_model=Result)
    async def query(payload: Request, request: HTTPRequest):
        return await service.execute(payload, token=bearer(request.headers))

    mount_acp_http(app, acp_server)
    app.mount("/mcp", mcp_http_app)
    # A2A tenant catch-all routes must be registered after our named routes.
    app.state.agent_card = add_a2a(app, service, live=a2a_live)
    app.state.a2a_live = a2a_live
    app.state.service = service
    app.state.mcp = mcp
    app.state.acp_server = acp_server
    return app
