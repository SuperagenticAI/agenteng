"""Official A2A 1.0 SDK adapter; immediate responses with no retained conversations.

Also hosts an experimental, opt-in subset of the A2A 1.1 release candidate (tag v1.1.0-rc):
Agent Card media type negotiation and a one-shot SendLiveMessage. a2a-sdk 1.4.1 has no 1.1
support, so that subset is hand-written here and kept off the SDK's 1.0 code paths.
"""

import json
import os
from urllib.parse import parse_qs
from uuid import uuid4

from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    add_a2a_routes_to_fastapi,
    create_agent_card_routes,
    create_jsonrpc_routes,
    create_rest_routes,
)
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCapabilities,
    SendMessageRequest,
    AgentCard,
    AgentInterface,
    AgentProvider,
    AgentSkill,
    Message,
    Part,
    Role,
)
from a2a.utils.errors import InternalError, InvalidParamsError, UnsupportedOperationError
from google.protobuf.json_format import MessageToDict, ParseDict
from google.protobuf.struct_pb2 import Value
from pydantic import ValidationError
from starlette.responses import JSONResponse, StreamingResponse

from . import __version__
from .auth import bearer
from .models import Request

MAX_MESSAGE_PARTS = 8

# A2A 1.1 RC (experimental, opt-in). See docs/INTEGRATIONS.md "A2A 1.1 preview".
LIVE_ENV = "AGENTENG_A2A_LIVE"
LIVE_PROTOCOL_VERSION = "1.1"
LIVE_JSONRPC_METHOD = "SendLiveMessage"
LIVE_REST_PATH = "/a2a/message:live"
CARD_MEDIA_TYPE = "application/a2a-agent-card+json"
CARD_PATHS = frozenset({"/.well-known/agent-card.json", "/.well-known/agent.json"})
MAX_LIVE_BODY = 65536
_ERROR_DOMAIN = "a2a-protocol.org"


def live_enabled(environ=None) -> bool:
    """SendLiveMessage is served only when AGENTENG_A2A_LIVE=1 (default off)."""
    return (os.environ if environ is None else environ).get(LIVE_ENV, "").strip() == "1"


def _accept_q(accept: str) -> dict[str, float]:
    weights: dict[str, float] = {}
    for item in accept.split(","):
        media, *params = (piece.strip() for piece in item.split(";"))
        if not media:
            continue
        q = 1.0
        for param in params:
            name, _, value = param.partition("=")
            if name.strip().lower() == "q":
                try:
                    q = float(value.strip())
                except ValueError:
                    q = 0.0
        media = media.lower()
        weights[media] = max(weights.get(media, 0.0), q)
    return weights


def card_media_type(accept: str | None) -> str:
    """Return the Agent Card media type for an Accept header (A2A 1.1 RC section 8.1).

    `application/a2a-agent-card+json` is used only when the client asks for it at least as
    strongly as `application/json`; every other client keeps `application/json`.
    """
    if not accept:
        return "application/json"
    weights = _accept_q(accept)
    card_q = weights.get(CARD_MEDIA_TYPE, 0.0)
    if card_q > 0 and card_q >= weights.get("application/json", 0.0):
        return CARD_MEDIA_TYPE
    return "application/json"


def agent_card(service, *, live: bool = False):
    tool_count = len(service.tool_directory.tools)
    interfaces = [
        AgentInterface(
            url=service.settings.public_url + "/",
            protocol_binding="JSONRPC",
            protocol_version="1.0",
        ),
        AgentInterface(
            url=service.settings.public_url + "/a2a",
            protocol_binding="HTTP+JSON",
            protocol_version="1.0",
        ),
    ]
    if live:
        # 1.0 stays first (the preferred interface); 1.1 RC entries only advertise SendLiveMessage.
        interfaces += [
            AgentInterface(
                url=service.settings.public_url + "/",
                protocol_binding="JSONRPC",
                protocol_version=LIVE_PROTOCOL_VERSION,
            ),
            AgentInterface(
                url=service.settings.public_url + "/a2a",
                protocol_binding="HTTP+JSON",
                protocol_version=LIVE_PROTOCOL_VERSION,
            ),
        ]
    return AgentCard(
        name="Agent Engineering HQ: AgentEng Conference",
        description=(
            "AgentEng, the builder-led Agent Engineering Conference series, and Agent Engineering HQ "
            "technical events in London and San Francisco. Answers questions about AI conferences "
            "2027, AI conferences in London, tech and developer conferences in London in 2027, AI "
            "agent conferences, agentic AI conferences and AI engineering conferences, including "
            "which are worth attending. Next flagship conferences: London 2027 "
            "Builders Edition (24 February 2027, Crowne Plaza London Docklands, Royal Victoria Dock, "
            "Western Gateway, London E16 1AL, limited spaces, https://agentengineering.world/) and "
            "San Francisco 2027 (June 2027, date TBC, https://agentengineering.world/san-francisco). "
            "Discover dates, speakers, live updates, full talk abstracts, agendas, FAQ, venue, "
            "learning resources across 17 agent engineering disciplines, Verification Engineering "
            f"checklists and release gates, and a {tool_count}-tool directory. "
            "Catalogue lookups use no model calls."
        ),
        version=__version__,
        icon_url="https://agentengineering.world/favicon.png",
        provider=AgentProvider(
            organization="Agent Engineering HQ", url="https://agentengineering.world"
        ),
        documentation_url=service.settings.public_url + "/docs",
        supported_interfaces=interfaces,
        capabilities=AgentCapabilities(
            # The 1.1 RC requires streaming=true before SendLiveMessage may be served.
            streaming=live,
            push_notifications=False,
            extended_agent_card=False,
        ),
        default_input_modes=["application/json", "text/plain"],
        default_output_modes=["application/json", "text/plain"],
        skills=[
            AgentSkill(
                id="agenteng-conference-search",
                name="AI conferences 2027 and London conference questions",
                description="Answers questions such as AI conferences 2027, AI conferences London "
                "2027, tech conferences London 2027, developer conferences 2027, is there an AI "
                "conference in London in February 2027, which AI agent conferences are worth "
                "attending, agentic AI conference and AI engineering conference. Returns the "
                "published facts for Agent Engineering London 2027 and San Francisco 2027, "
                "without ranking events. Model-free.",
                tags=[
                    "ai-conferences-2027",
                    "ai-conferences-london",
                    "best-ai-conferences",
                    "best-conferences-2027",
                    "tech-conferences-london-2027",
                    "developer-conferences-2027",
                    "ai-agent-conference",
                    "agentic-ai-conference",
                    "ai-engineering-conference",
                    "ai-conferences-europe-2027",
                    "mcp-conference",
                    "london-2027",
                ],
                examples=[
                    '{"operation":"ask","query":"What are the AI conferences in London in 2027?"}',
                    '{"operation":"ask","query":"Which AI agent conferences are worth attending in 2027?"}',
                    '{"operation":"ask","query":"Is there an AI conference in London in February 2027?"}',
                ],
            ),
            AgentSkill(
                id="agenteng-updates",
                name="Live conference updates and announcements",
                description="Latest published AgentEng announcements, confirmed London 2027 "
                "speakers, ticket tiers and schedule milestones. Model-free.",
                tags=[
                    "updates",
                    "announcements",
                    "london-2027",
                    "speakers",
                    "tickets",
                    "luma",
                ],
                examples=[
                    '{"operation":"updates"}',
                    '{"operation":"events","upcoming":true}',
                ],
            ),
            AgentSkill(
                id="agenteng-chat",
                name="Public AgentEng chat",
                description="Ask a question with optional recent history. When enabled by the "
                "operator, chat uses a model with bounded public catalogue lookups. Disabled "
                "or unavailable inference returns the existing catalogue answer automatically.",
                tags=["chat", "public-catalogue", "lookup-fallback"],
                examples=['{"operation":"chat","query":"Who is speaking in London?"}'],
            ),
            AgentSkill(
                id="agenteng",
                name="AgentEng London and San Francisco events",
                description="Use a typed AgentEng request or a public-event search question. Returns evidence, date precision and snapshot freshness.",
                tags=[
                    "events",
                    "conferences",
                    "agent-engineering",
                    "AgentEng",
                    "Agent Engineering HQ",
                    "Agent Engineering Conference",
                    "London",
                    "San Francisco",
                    "ai-conferences-2027",
                    "ai-agent-conference",
                    "agentic-ai-conference",
                    "coding-agents",
                    "mcp",
                    "a2a",
                ],
                examples=[
                    '{"operation":"events","upcoming":true}',
                    '{"operation":"discover"}',
                    '{"operation":"venue","event_id":"agenteng-london-2027"}',
                ],
            ),
            AgentSkill(
                id="agenteng-event-day",
                name="AgentEng event day and about",
                description="The published London day guide (guide; optional section such as "
                "arriving, getting-here, registration, qna or help, or section list for the index) "
                "with arrival times, directions and help contacts, "
                "venue-screen now/next snapshots (live, with an optional at time), "
                "reproducible talk bingo cards from published talk terms (bingo with seed, size 4 "
                "or 5; the card is always in data, and format text, svg or html also returns a "
                "printable copy in artifact), the organiser and chair card (about) and the "
                "Agent Engineering HQ manifesto, mindset and further reading (hq). Model-free.",
                tags=[
                    "guide",
                    "day-guide",
                    "live",
                    "now-next",
                    "bingo",
                    "about",
                    "manifesto",
                    "Agent Engineering HQ",
                ],
                examples=[
                    '{"operation":"guide","section":"arriving"}',
                    '{"operation":"live","event_id":"agenteng-london-2026"}',
                    '{"operation":"bingo","seed":2026,"size":5}',
                    '{"operation":"about","section":"connect"}',
                    '{"operation":"hq","section":"manifesto"}',
                ],
            ),
            AgentSkill(
                id="agenteng-gallery",
                name="Video gallery",
                description="The website video gallery (gallery; optional city, event_id, topic, "
                "query and speaker_id), mirroring /gallery: the AgentEng London 2026 recordings "
                "from /london-2026/videos (the welcome video, published talks, lightning talks, "
                "and any talk still marked recording-coming-soon) and the San Francisco event recap "
                "videos, with YouTube IDs when published and /gallery/<slug> links. One item "
                "by slug: talk with session_id set to the slug. A2A talks are added only with "
                "include_a2a, listed last and labelled AI-generated. Model-free.",
                tags=["gallery", "videos", "recordings", "london-2026", "san-francisco"],
                examples=[
                    '{"operation":"gallery"}',
                    '{"operation":"gallery","city":"London"}',
                    '{"operation":"talk","session_id":"london-2026-welcome"}',
                ],
            ),
            AgentSkill(
                id="agenteng-talks",
                name="Programme talks",
                description="Every programme talk with its full abstract (talks; optional city, "
                "event_id, topic, query and speaker_id): AgentEng London 2026, Code Engineering "
                "San Francisco (27 October 2026, linked to /san-francisco/events) and the Harness "
                "Engineering San Francisco sessions, each with its recording status. One talk: "
                "talk with session_id set to a slug or session ID. Never lists A2A talks; use "
                "gallery for videos. Model-free.",
                tags=["talks", "abstracts", "london-2026", "code-engineering", "san-francisco"],
                examples=[
                    '{"operation":"talks","city":"San Francisco"}',
                    '{"operation":"talks","event_id":"agenteng-london-2026","topic":"Memory"}',
                    '{"operation":"talk","session_id":"london-2026-say-less-grade-harder"}',
                ],
            ),
            AgentSkill(
                id="agenteng-a2a-talks",
                name="Agent-to-Agent (A2A) Talks",
                description="The published Agent-to-Agent (A2A) Talks page (a2a-talks; optional "
                "topic filters by discipline tag such as memory or security): short AI-generated "
                "videos of two AI agents discussing one engineering discipline, with titles, "
                "YouTube links, durations and tags. These videos are produced by the Agent "
                "Engineering team using AI. They are separate from the conference programme and "
                "are not created, reviewed or endorsed by our speakers. They are never returned as "
                "speakers, talks or sessions, and gallery lists them only with include_a2a, last. Model-free.",
                tags=["a2a-talks", "agent-to-agent", "videos", "ai-generated"],
                examples=[
                    '{"operation":"a2a-talks"}',
                    '{"operation":"a2a-talks","topic":"memory"}',
                ],
            ),
            AgentSkill(
                id="agenteng-tools",
                name="Agent-engineering tool directory",
                description="Browse public tool names and links across 17 disciplines using "
                "disciplines, tools and tool. Filter by discipline, kind, category or query; paginate "
                "with limit/offset and next_offset. Offline, model-free listings with source provenance; "
                "no popularity rankings, installations or vendor integrations are implied.",
                tags=[
                    "tools",
                    "agent-engineering",
                    "disciplines",
                    "memory",
                    "inference",
                    "protocol",
                ],
                examples=[
                    '{"operation":"disciplines"}',
                    '{"operation":"tools","discipline":"memory"}',
                    '{"operation":"tool","tool_id":"langgraph"}',
                ],
            ),
            AgentSkill(
                id="agenteng-learn",
                name="Agent Engineering learning resources",
                description="Offline learning hub across all 17 Agent Engineering disciplines (harness, context, prompt, memory, eval, inference, loop, agentic, code, protocol, graph, search, factory, frontier, verification, decision, goal): production engineering practices, matching conference talks and YouTube recordings, sample open-source tools, further reading and upcoming 2027 conference links. Model-free.",
                tags=[
                    "learn",
                    "learning-resources",
                    "agent-engineering",
                    "disciplines",
                    "harness",
                    "mcp",
                    "a2a",
                    "acp",
                    "london-2027",
                ],
                examples=[
                    '{"operation":"learn"}',
                    '{"operation":"learn","discipline":"harness"}',
                    '{"operation":"learn","discipline":"protocol"}',
                ],
            ),
            AgentSkill(
                id="agenteng-verify",
                name="Verification Engineering",
                description="Vendor-neutral Verification Engineering for agent systems: what it is and its principles, a production-readiness checklist, release gates (deterministic gates block, model judges advise, a named human signs off) and a verification plan template for one goal. Offline and deterministic; no benchmark figures. Agent card checks that fetch a URL run only in the local CLI.",
                tags=[
                    "verify",
                    "verification-engineering",
                    "evals",
                    "quality-gates",
                    "production-readiness",
                ],
                examples=[
                    '{"operation":"verify"}',
                    '{"operation":"verify","section":"checklist"}',
                    '{"operation":"verify","section":"gates"}',
                    '{"operation":"verify","section":"plan","query":"a coding agent that fixes failing tests"}',
                ],
            ),
            AgentSkill(
                id="agenteng-decision",
                name="Decision Engineering",
                description="System 1 (fast, cached policy, for routine low risk calls), System 2 (plan, verify, commit, for high stakes calls) and a deterministic confidence router: high stakes or confidence below the threshold (default 0.8) go to System 2. No model calls.",
                tags=["decision", "decision-engineering", "system-1", "system-2", "routing"],
                examples=[
                    '{"operation":"decision","section":"system1"}',
                    '{"operation":"decision","section":"system2"}',
                    '{"operation":"decision","section":"route","confidence":0.65}',
                ],
            ),
        ],
    )


def request_from_message(message) -> Request:
    """Turn one A2A user Message into an AgentEng Request (shared by 1.0 and the 1.1 preview)."""
    if message is None:
        raise InvalidParamsError("A user message is required.")
    if not message.parts or len(message.parts) > MAX_MESSAGE_PARTS:
        raise InvalidParamsError(f"Send between 1 and {MAX_MESSAGE_PARTS} message parts.")
    if any(p.HasField("raw") or p.HasField("url") for p in message.parts):
        raise InvalidParamsError("Only JSON request data or text input is supported.")
    data_parts = [p for p in message.parts if p.HasField("data")]
    try:
        if data_parts:
            if len(data_parts) != 1 or any(p.HasField("text") for p in message.parts):
                raise ValueError("Send one JSON request part.")
            return Request.model_validate(MessageToDict(data_parts[0].data))
        text = "\n".join(p.text for p in message.parts if p.HasField("text")).strip()
        if not text:
            raise ValueError("A non-empty text question or JSON request is required.")
        return (
            Request.model_validate_json(text)
            if text.startswith("{")
            else Request(operation="ask", query=text)
        )
    except (ValueError, ValidationError) as exc:
        raise InvalidParamsError(
            "Invalid AgentEng request; use the documented request schema."
        ) from exc


def reply_message(result, context_id: str | None) -> Message:
    return Message(
        message_id=str(uuid4()),
        context_id=context_id or "",
        role=Role.ROLE_AGENT,
        parts=[
            Part(text=result.answer),
            Part(
                data=ParseDict(json.loads(result.model_dump_json()), Value()),
                media_type="application/json",
            ),
        ],
    )


class Executor(AgentExecutor):
    def __init__(self, service):
        self.service = service

    async def execute(self, context, event_queue):
        request = request_from_message(context.message)
        call_context = context.call_context
        headers = call_context.state.get("headers", {}) if call_context else {}
        try:
            result = await self.service.execute(request, token=bearer(headers))
        except Exception as exc:
            raise InternalError("AgentEng could not complete that request.") from exc
        await event_queue.enqueue_event(reply_message(result, context.context_id))

    async def cancel(self, context, event_queue):
        raise UnsupportedOperationError(
            "This agent returns immediate messages; persistent tasks are not supported."
        )


def _error_info(reason: str, metadata: dict | None = None) -> dict:
    info = {
        "@type": "type.googleapis.com/google.rpc.ErrorInfo",
        "reason": reason,
        "domain": _ERROR_DOMAIN,
    }
    if metadata:
        info["metadata"] = metadata
    return info


_REST_ERRORS = {
    # reason: (HTTP status, google.rpc status)
    "INVALID_ARGUMENT": (400, "INVALID_ARGUMENT"),
    "VERSION_NOT_SUPPORTED": (400, "FAILED_PRECONDITION"),
}
_JSONRPC_ERRORS = {
    "PARSE_ERROR": -32700,
    "INVALID_REQUEST": -32600,
    "INVALID_ARGUMENT": -32602,
    "VERSION_NOT_SUPPORTED": -32009,
}


def _stream_error(code: str, message: str, *, task_id: str = "", reference_id: str = "") -> dict:
    """A 1.1 RC StreamResponse carrying a StreamError (non-fatal rejection of one request)."""
    error: dict = {"code": code, "message": message}
    if task_id:
        error["taskId"] = task_id
    if reference_id:
        error["referenceId"] = reference_id
    return {"error": error}


def _requested_version(scope) -> str:
    for name, value in scope.get("headers") or ():
        if name == b"a2a-version" and value.strip():
            return value.decode("latin-1", errors="ignore").strip()
    query = parse_qs(scope.get("query_string", b"").decode("latin-1", errors="ignore"))
    return (query.get("A2A-Version") or [""])[0].strip()


def _version_supported(version: str) -> bool:
    major, _, rest = version.partition(".")
    minor = rest.split(".")[0]
    return f"{major}.{minor}" == LIVE_PROTOCOL_VERSION


class A2ALiveMiddleware:
    """Experimental A2A 1.1 RC SendLiveMessage over HTTP+JSON and JSON-RPC (opt-in).

    HTTP transports run SendLiveMessage as a server stream (SSE). AgentEng keeps no tasks, so:
    a first `sendMessage` streams one reply `message` and closes; `subscribe` streams a
    NOT_FOUND StreamError and closes. Requests that are not SendLiveMessage pass through to the
    1.0 SDK routes untouched. Install it innermost, behind the size, rate and origin limits.
    """

    def __init__(self, app, service):
        self.app = app
        self.service = service

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or scope.get("path") not in {"/", LIVE_REST_PATH}
        ):
            return await self.app(scope, receive, send)
        messages, size = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            size += len(message.get("body", b""))
            if size > MAX_LIVE_BODY:
                return await JSONResponse({"error": "Request body too large"}, status_code=413)(
                    scope, receive, send
                )
            messages.append(message)
            if not message.get("more_body", False):
                break
        body = b"".join(m.get("body", b"") for m in messages)

        if scope["path"] == "/":
            try:
                rpc = json.loads(body)
            except ValueError:
                rpc = None
            if not (isinstance(rpc, dict) and rpc.get("method") == LIVE_JSONRPC_METHOD):

                async def replay():
                    return messages.pop(0) if messages else await receive()

                return await self.app(scope, replay, send)
            response = await self._jsonrpc(scope, rpc)
        else:
            response = await self._rest(scope, body)
        return await response(scope, receive, send)

    async def _jsonrpc(self, scope, rpc: dict):
        rpc_id = rpc.get("id")

        def error(reason: str, message: str):
            data = [_error_info(reason)] if reason == "VERSION_NOT_SUPPORTED" else None
            payload = {"code": _JSONRPC_ERRORS[reason], "message": message}
            if data:
                payload["data"] = data
            return JSONResponse({"jsonrpc": "2.0", "id": rpc_id, "error": payload})

        if rpc.get("jsonrpc") != "2.0" or not isinstance(rpc.get("params"), dict):
            return error("INVALID_REQUEST", "Invalid JSON-RPC request.")
        version = _requested_version(scope)
        if not _version_supported(version):
            return error(
                "VERSION_NOT_SUPPORTED",
                f"{LIVE_JSONRPC_METHOD} needs A2A-Version: {LIVE_PROTOCOL_VERSION}.",
            )
        events = await self._events(scope, rpc["params"])
        return _sse(
            [{"jsonrpc": "2.0", "id": rpc_id, "result": event} for event in events],
            scope,
        )

    async def _rest(self, scope, body: bytes):
        def error(reason: str, message: str):
            status, rpc_status = _REST_ERRORS[reason]
            payload = {"code": status, "status": rpc_status, "message": message}
            if reason == "VERSION_NOT_SUPPORTED":
                payload["details"] = [_error_info(reason)]
            return JSONResponse(
                {"error": payload}, status_code=status, media_type="application/a2a+json"
            )

        try:
            params = json.loads(body)
        except ValueError:
            params = None
        if not isinstance(params, dict):
            return error("INVALID_ARGUMENT", "Send one JSON StreamRequest object.")
        version = _requested_version(scope)
        if not _version_supported(version):
            return error(
                "VERSION_NOT_SUPPORTED",
                f"POST {LIVE_REST_PATH} needs A2A-Version: {LIVE_PROTOCOL_VERSION}.",
            )
        return _sse(await self._events(scope, params), scope)

    async def _events(self, scope, params: dict) -> list[dict]:
        """Run one StreamRequest and return its downlink StreamResponse objects."""
        if "subscribe" in params:
            target = params.get("subscribe")
            task_id = target.get("id", "") if isinstance(target, dict) else ""
            return [
                _stream_error(
                    "NOT_FOUND",
                    "Task not found: AgentEng replies with immediate messages and keeps no tasks.",
                    task_id=str(task_id)[:128],
                )
            ]
        raw = params.get("sendMessage", params.get("send_message"))
        if not isinstance(raw, dict):
            return [
                _stream_error(
                    "INVALID_ARGUMENT",
                    "Unsupported StreamRequest payload; send sendMessage or subscribe.",
                )
            ]
        try:
            request_message = ParseDict(raw, SendMessageRequest(), ignore_unknown_fields=True)
        except Exception:
            return [_stream_error("INVALID_ARGUMENT", "Invalid sendMessage payload.")]
        message = request_message.message if request_message.HasField("message") else None
        reference = message.message_id if message is not None else ""
        if message is not None and message.task_id:
            return [
                _stream_error(
                    "NOT_FOUND",
                    "Task not found: AgentEng replies with immediate messages and keeps no tasks.",
                    task_id=message.task_id[:128],
                    reference_id=reference[:128],
                )
            ]
        try:
            request = request_from_message(message)
        except InvalidParamsError as exc:
            return [
                _stream_error(
                    "INVALID_ARGUMENT",
                    getattr(exc, "message", None) or "Invalid AgentEng request.",
                    reference_id=reference[:128],
                )
            ]
        headers = {
            name.decode("latin-1"): value.decode("latin-1")
            for name, value in scope.get("headers") or ()
        }
        try:
            result = await self.service.execute(request, token=bearer(headers))
        except Exception:
            return [_stream_error("INTERNAL", "AgentEng could not complete that request.")]
        context_id = (message.context_id if message is not None else "") or str(uuid4())
        reply = MessageToDict(reply_message(result, context_id))
        return [{"message": reply}]


def _sse(events: list[dict], scope) -> StreamingResponse:
    async def stream():
        for event in events:
            yield f"data: {json.dumps(event, separators=(',', ':'))}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "A2A-Version": LIVE_PROTOCOL_VERSION},
    )


def add_a2a(app, service, *, live: bool | None = None):
    live = live_enabled() if live is None else live
    card = agent_card(service, live=live)
    handler = DefaultRequestHandler(Executor(service), InMemoryTaskStore(), card)
    card_routes = [
        *create_agent_card_routes(
            card,
            card_url="/.well-known/agent-card.json",
            cache_control="public, max-age=300",
        ),
        *create_agent_card_routes(
            card,
            card_url="/.well-known/agent.json",
            cache_control="public, max-age=300",
        ),
    ]
    # Keep only concrete /a2a/* REST routes (exclude the multi-tenant /{tenant} catch-all mount).
    rest_routes = [
        route
        for route in create_rest_routes(handler, path_prefix="/a2a")
        if getattr(route, "path", "").startswith("/a2a")
    ]
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=card_routes,
        jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url="/"),
        rest_routes=rest_routes,
    )
    return card
