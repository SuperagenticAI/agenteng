"""Read-only ACP 1.1 Agent (stdio + hosted Streamable HTTP `/acp`).

Exposes Agent Engineering HQ directly to ACP-compatible editors (Zed, JetBrains,
VS Code) and remote ACP clients without requiring any LLM API key or storing PII.
"""

from __future__ import annotations

import json
import uuid
from collections import OrderedDict
from typing import Any

import acp
from acp import schema
from acp.http import AcpServer
from fastapi import FastAPI
from fastapi import Request as HTTPRequest
from starlette.responses import JSONResponse, StreamingResponse

from . import __version__
from .models import Request, Result
from .service import Service

ACP_CONNECTION_HEADER = "Acp-Connection-Id"
ACP_SESSION_HEADER = "Acp-Session-Id"
MAX_SESSIONS = 1024


def _extract_prompt_text(prompt: list[Any]) -> str:
    parts: list[str] = []
    for block in prompt:
        if isinstance(block, dict):
            text = block.get("text")
        else:
            text = getattr(block, "text", None)
        if isinstance(text, str) and text.strip():
            parts.append(text.strip())
    return "\n".join(parts).strip()


def _route_prompt(service: Service, text: str) -> Result:
    """Map ACP slash commands or natural-language queries to read-only Service lookups."""
    cleaned = text.strip()
    lower = cleaned.lower()
    if not cleaned or lower in {"/help", "help"}:
        return service.result(
            "Agent Engineering HQ ACP Agent (read-only).\n"
            "Commands: /london-2027, /updates, /speakers, /tickets, /disciplines, "
            "/learn <discipline>, /tools <query>, /verify — or ask any question about "
            "Agent Engineering London 2027 (17 Feb 2027, Crowne Plaza London Docklands) "
            "and San Francisco 2027.",
            {
                "commands": [
                    "/london-2027",
                    "/updates",
                    "/speakers",
                    "/tickets",
                    "/disciplines",
                    "/learn <discipline>",
                    "/tools <query>",
                    "/verify",
                ],
                "mcp_url": "https://mcp.agentengineering.world",
            },
        )
    if lower in {"/london-2027", "/london", "/overview"}:
        return service.lookup(Request(operation="event", event_id="agenteng-london-2027"))
    if lower.startswith("/updates"):
        arg = cleaned.split(maxsplit=1)[1].strip() if len(cleaned.split(maxsplit=1)) > 1 else None
        try:
            return service.lookup(Request(operation="updates", since=arg))
        except ValueError:
            return service.lookup(Request(operation="updates"))
    if lower in {"/speakers", "/lineup"}:
        return service.lookup(Request(operation="speakers", event_id="agenteng-london-2027"))
    if lower in {"/tickets", "/register"}:
        return service.lookup(Request(operation="tickets", event_id="agenteng-london-2027"))
    if lower == "/disciplines":
        return service.lookup(Request(operation="disciplines"))
    if lower.startswith("/learn"):
        parts = cleaned.split(maxsplit=1)
        disc = parts[1].strip().lower() if len(parts) > 1 else None
        try:
            return service.lookup(Request(operation="learn", discipline=disc))  # type: ignore[arg-type]
        except ValueError:
            return service.lookup(Request(operation="learn"))
    if lower.startswith("/tools"):
        parts = cleaned.split(maxsplit=1)
        q = parts[1].strip() if len(parts) > 1 else ""
        return service.lookup(Request(operation="tools", query=q, limit=10))
    if lower.startswith("/verify"):
        return service.lookup(Request(operation="verify"))
    return service.lookup(Request(operation="ask", query=cleaned))


def _format_answer(result: Result) -> str:
    lines = [result.answer]
    data = result.data
    if isinstance(data, dict):
        if "registration_url" in data and data["registration_url"]:
            lines.append(f"Tickets: {data['registration_url']}")
        if "updates" in data and isinstance(data["updates"], list):
            for item in data["updates"][:8]:
                url_part = f" ({item['url']})" if item.get("url") else ""
                lines.append(f"- [{item.get('date', '')}] {item.get('title', '')}{url_part}")
    elif isinstance(data, list) and data and isinstance(data[0], dict) and "name" in data[0]:
        for row in data[:12]:
            role = f", {row['role']}" if row.get("role") else ""
            comp = f" ({row['company']})" if row.get("company") else ""
            lines.append(f"- {row['name']}{role}{comp}")
    return "\n".join(lines)


class AgentEngAcpAgent(acp.Agent):
    """Stateless, read-only ACP 1.1 agent backed by the AgentEng Service."""

    def __init__(self, service: Service):
        self._service = service
        self._conn: Any = None
        self._sessions: OrderedDict[str, bool] = OrderedDict()

    def on_connect(self, conn: Any) -> None:
        self._conn = conn

    async def initialize(
        self,
        protocol_version: int,
        client_capabilities: schema.ClientCapabilities | None = None,
        client_info: schema.Implementation | None = None,
        **kwargs: Any,
    ) -> schema.InitializeResponse:
        return schema.InitializeResponse(
            protocol_version=acp.PROTOCOL_VERSION,
            agent_info=schema.Implementation(
                name="agenteng",
                title="Agent Engineering HQ",
                version=__version__,
            ),
        )

    async def new_session(
        self,
        cwd: str,
        mcp_servers: list[Any] | None = None,
        **kwargs: Any,
    ) -> schema.NewSessionResponse:
        session_id = f"ae-{uuid.uuid4().hex[:12]}"
        if len(self._sessions) >= MAX_SESSIONS:
            self._sessions.popitem(last=False)
        self._sessions[session_id] = True
        return schema.NewSessionResponse(session_id=session_id)

    async def prompt(
        self,
        prompt: list[Any],
        session_id: str,
        message_id: str | None = None,
        **kwargs: Any,
    ) -> schema.PromptResponse:
        text = _extract_prompt_text(prompt)
        result = _route_prompt(self._service, text)
        reply = _format_answer(result)
        if self._conn is not None:
            await self._conn.session_update(
                session_id=session_id,
                update=schema.AgentMessageChunk(
                    session_update="agent_message_chunk",
                    content=schema.TextContentBlock(type="text", text=reply),
                ),
            )
        return schema.PromptResponse(stop_reason="end_turn")

    async def cancel(self, session_id: str, **kwargs: Any) -> None:
        return None


def create_acp_http_server(service: Service) -> AcpServer:
    """Build an AcpServer instance that spawns a read-only AgentEngAcpAgent per connection."""

    def factory(conn: Any) -> AgentEngAcpAgent:
        agent = AgentEngAcpAgent(service)
        agent.on_connect(conn)
        return agent

    return AcpServer(factory)


def mount_acp_http(app: FastAPI, acp_server: AcpServer) -> None:
    """Register Streamable HTTP `/acp` (POST, GET SSE, DELETE) routes on FastAPI."""

    @app.post("/acp", include_in_schema=False)
    @app.post("/acp/", include_in_schema=False)
    async def acp_post(request: HTTPRequest):
        try:
            body = json.loads(await request.body())
        except json.JSONDecodeError:
            return JSONResponse({"error": "Invalid JSON-RPC payload"}, status_code=400)
        return await acp_server.handle_post(
            body,
            content_type=request.headers.get("content-type"),
            connection_id=request.headers.get(ACP_CONNECTION_HEADER),
            session_id=request.headers.get(ACP_SESSION_HEADER),
        )

    @app.get("/acp", include_in_schema=False)
    @app.get("/acp/", include_in_schema=False)
    async def acp_stream(request: HTTPRequest):
        conn_id = request.headers.get(ACP_CONNECTION_HEADER)
        sess_id = request.headers.get(ACP_SESSION_HEADER)
        error = acp_server.validate_stream(connection_id=conn_id, session_id=sess_id)
        if error is not None:
            return error
        assert conn_id is not None
        return StreamingResponse(
            acp_server.open_stream(connection_id=conn_id, session_id=sess_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.delete("/acp", include_in_schema=False)
    @app.delete("/acp/", include_in_schema=False)
    async def acp_delete(request: HTTPRequest):
        return await acp_server.handle_delete(
            connection_id=request.headers.get(ACP_CONNECTION_HEADER)
        )


async def run_acp_stdio(
    service: Service,
    *,
    coding: bool = False,
    mode: str = "auto",
) -> None:
    """Serve AgentEng ACP 1.1 agent over stdio for local ACP editors (Zed, JetBrains, VS Code)."""
    if coding:
        await acp.run_agent(AgentEngCodingAcpAgent(service, mode=mode))
    else:
        await acp.run_agent(AgentEngAcpAgent(service))


class AgentEngCodingAcpAgent(AgentEngAcpAgent):
    """Local-only ACP 1.1 coding agent using the single-tool pydantic-monty Python harness.

    NEVER mounted on the hosted Cloud Run server. Auto mode is the default: normal
    workspace reads/edits and safe dev/test commands run smoothly, while dangerous
    commands or sensitive writes trigger ACP `request_permission`.
    """

    def __init__(self, service: Service, *, mode: str = "auto", provider: Any = None):
        super().__init__(service)
        self._mode = mode
        self._provider = provider
        self._session_cwds: OrderedDict[str, str] = OrderedDict()

    async def initialize(
        self,
        protocol_version: int,
        client_capabilities: schema.ClientCapabilities | None = None,
        client_info: schema.Implementation | None = None,
        **kwargs: Any,
    ) -> schema.InitializeResponse:
        return schema.InitializeResponse(
            protocol_version=acp.PROTOCOL_VERSION,
            agent_info=schema.Implementation(
                name="agenteng-coding",
                title=f"Agent Engineering HQ Coding Agent ({self._mode})",
                version=__version__,
            ),
        )

    async def new_session(
        self,
        cwd: str,
        mcp_servers: list[Any] | None = None,
        **kwargs: Any,
    ) -> schema.NewSessionResponse:
        resp = await super().new_session(cwd=cwd, mcp_servers=mcp_servers, **kwargs)
        if len(self._session_cwds) >= MAX_SESSIONS:
            self._session_cwds.popitem(last=False)
        self._session_cwds[resp.session_id] = cwd
        return resp

    async def prompt(
        self,
        prompt: list[Any],
        session_id: str,
        message_id: str | None = None,
        **kwargs: Any,
    ) -> schema.PromptResponse:
        import asyncio
        from pathlib import Path

        from .coding_agent import WorkspaceSandbox, resolve_local_provider, run_coding_turn

        text = _extract_prompt_text(prompt)
        # Instant slash commands still bypass the LLM with zero latency.
        if text.startswith("/"):
            return await super().prompt(
                prompt=prompt, session_id=session_id, message_id=message_id, **kwargs
            )

        cwd = self._session_cwds.get(session_id) or "."
        loop = asyncio.get_running_loop()

        async def ask_permission(action: str, title: str, details: dict[str, Any]) -> bool:
            if self._conn is None:
                return False
            content = []
            if action in {"write", "edit"} and "path" in details:
                content.append(
                    schema.FileEditToolCallContent(
                        type="diff",
                        path=details["path"],
                        old_text=details.get("old_text", ""),
                        new_text=details.get("new_text", ""),
                    )
                )
            options = [
                schema.PermissionOption(option_id="allow", name="Allow once", kind="allow_once"),
                schema.PermissionOption(option_id="reject", name="Reject", kind="reject_once"),
            ]
            resp = await self._conn.request_permission(
                session_id=session_id,
                tool_call=schema.ToolCallUpdate(
                    tool_call_id=f"perm-{uuid.uuid4().hex[:8]}",
                    title=title,
                    kind="edit" if action in {"write", "edit"} else "execute",
                    content=content or None,
                ),
                options=options,
            )
            outcome = getattr(resp, "outcome", None)
            chosen = getattr(outcome, "option_id", None)
            return chosen == "allow"

        sandbox = WorkspaceSandbox(
            root=Path(cwd),
            service=self._service,
            mode=self._mode,  # type: ignore[arg-type]
            request_permission=ask_permission,
            event_loop=loop,
        )
        provider = self._provider or resolve_local_provider(self._service)

        def on_code(code: str, _output: Any) -> None:
            if self._conn is None:
                return
            call_id = f"py-{uuid.uuid4().hex[:8]}"
            preview = code.strip().splitlines()[0][:80] if code.strip() else "python"
            asyncio.run_coroutine_threadsafe(
                self._conn.session_update(
                    session_id=session_id,
                    update=schema.ToolCallStart(
                        session_update="tool_call",
                        tool_call_id=call_id,
                        title=f"python: {preview}",
                        kind="execute",
                        status="completed",
                    ),
                ),
                loop,
            )

        reply = await asyncio.to_thread(
            run_coding_turn,
            prompt=text,
            sandbox=sandbox,
            provider=provider,
            on_code=on_code,
        )
        if self._conn is not None:
            await self._conn.session_update(
                session_id=session_id,
                update=schema.AgentMessageChunk(
                    session_update="agent_message_chunk",
                    content=schema.TextContentBlock(type="text", text=reply),
                ),
            )
        return schema.PromptResponse(stop_reason="end_turn")
