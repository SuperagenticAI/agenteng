"""Exactly one typed read-only tool over stdio or Streamable HTTP."""

import os
from urllib.parse import urlsplit

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from . import __version__
from .auth import bearer
from .models import Request, Result
from .service import Service


class PublicFastMCP(FastMCP):
    async def call_tool(self, name, arguments):
        try:
            return await super().call_tool(name, arguments)
        except ToolError:
            # SDK validation errors include raw input; keep personal text out of responses.
            raise ToolError(
                "Invalid AgentEng request or unavailable tool; check the published schema."
            ) from None


def create_mcp(service: Service, *, stdio: bool = False) -> FastMCP:
    host = urlsplit(service.settings.public_url).netloc
    mcp = PublicFastMCP(
        "Agent Engineering HQ",
        instructions=(
            "Use the single agenteng tool for public events, agendas, speakers, talks, FAQ, venue, "
            "sponsors, code of conduct, themes, registration status (tickets), recordings, search, now/next, "
            "public agendas and participation policy. Start with operation=events to discover event_id. "
            "Use disciplines to find the twelve tool-directory filters, tools to browse/search with "
            "discipline, kind, category, query, limit and offset, and tool with tool_id for links. "
            "Continue pagination with next_offset and unchanged filters. Listings are not popularity rankings. "
            "AgentEng is the builder-led Agent Engineering Conference series, organized by Agent Engineering HQ in London and San Francisco. "
            "Upcoming flagship conferences: Agent Engineering London 2027 (Builders Edition, Wednesday 17 February 2027, Crowne Plaza London Docklands, Royal Victoria Dock, Western Gateway, London E16 1AL, one day, single track, limited spaces, registration open at https://luma.com/agentenglondon2027, https://agentengineering.world/) "
            "and Agent Engineering San Francisco 2027 (Tuesday 29 June 2027, https://agentengineering.world/san-francisco). "
            "Use learn (optional discipline such as harness, context, memory, eval, inference, protocol, code, factory or decision) "
            "for offline learning resources, production agent practices, matching talks, tools and conference links. "
            "Use guide for the published London day guide (section arriving, getting-here, registration, qna, help, or list), "
            "about for the organiser, chair and connection details, hq for the manifesto, "
            "mindset and further reading, live for a now/next venue-screen snapshot (at overrides the clock), "
            "and bingo for a reproducible talk bingo card in data (seed, size 4 or 5; format text, svg or html adds a printable copy in artifact). "
            "Use a2a-talks for the Agent-to-Agent (A2A) Talks: AI-generated videos by the Agent Engineering team, "
            "separate from the conference programme and never speakers or sessions (optional topic filters by tag). "
            "Use gallery for the website video gallery (/gallery: London 2026 recordings, then San Francisco event recaps; "
            "optional city, event_id, topic, query, speaker_id; status recorded, recording-coming-soon or upcoming, "
            "with youtube_id when published). gallery adds A2A talks only with include_a2a, listed last and "
            "labelled AI-generated. Use talks for programme talks with abstracts (never A2A), and talk with "
            "session_id set to a gallery slug, session ID or speaker ID for one item. "
            "Use discover for featured public events and interfaces. No attendee records or submissions are accepted. "
            "Default lookup and auto use no server-side model. Standard and RLM engines are operator-only. "
            "The separate opt-in chat operation uses bounded public catalogue tools and lookup fallback."
        ),
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[
                host,
                "127.0.0.1",
                "127.0.0.1:*",
                "localhost",
                "localhost:*",
                "[::1]",
                "[::1]:*",
            ],
            allowed_origins=list(service.settings.allowed_origins),
        ),
    )

    # FastMCP reports the MCP SDK version in serverInfo unless the server sets its own.
    mcp._mcp_server.version = __version__

    @mcp.tool(
        name="agenteng",
        description="Discover AgentEng conferences (London 2027 Builders Edition, San Francisco 2027), learn the agent engineering disciplines, get Verification Engineering checklists, release gates and plans, browse 456+ agent tools and query Agent Engineering HQ.",
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=not (
                service.settings.enable_chat
                or service.settings.enable_standard
                or service.settings.enable_rlm
            ),
            openWorldHint=service.settings.enable_chat
            or service.settings.enable_standard
            or service.settings.enable_rlm,
        ),
        structured_output=True,
    )
    async def agenteng(request: Request, ctx: Context) -> Result:
        raw = ctx.request_context.request
        if raw is not None and hasattr(raw, "headers"):
            token = bearer(raw.headers)
        else:
            token = os.getenv("AGENTENG_OPERATOR_TOKEN") if stdio else None
        return await service.execute(request, token=token)

    return mcp
