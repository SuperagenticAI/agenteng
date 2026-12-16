"""MCP Server Card (beta extension, opt-in): static pre-connection metadata for the hosted MCP.

Tracks the official Server Cards extension (modelcontextprotocol/ext-server-card, SEP-2127),
which is Beta and still pre-release. The pinned mcp 2.3.0 has no Server Card support, so the card is
generated here from the same metadata the MCP server reports at runtime. It is served only
when AGENTENG_MCP_SERVER_CARD=1. The card is advisory; clients still negotiate over
`server/discover` or `initialize`.
"""

import os

from . import __version__

SERVER_CARD_ENV = "AGENTENG_MCP_SERVER_CARD"
SERVER_CARD_SCHEMA = "https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json"
SERVER_CARD_MEDIA_TYPE = "application/mcp-server-card+json"
AI_CATALOG_MEDIA_TYPE = "application/ai-catalog+json"
SERVER_CARD_NAME = "world.agentengineering/agenteng"
AI_CATALOG_IDENTIFIER = "urn:air:agentengineering.world:mcp:agenteng"
# 2026-07-28 clients use `server/discover`; 2025-11-25 clients still use `initialize`.
SUPPORTED_PROTOCOL_VERSIONS = ("2026-07-28", "2025-11-25")


def server_card_enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SERVER_CARD_ENV, "").strip() == "1"


def negotiated_media_type(accept: str | None, specific: str) -> str:
    """Return `specific` when Accept asks for it at least as strongly as application/json."""
    weights: dict[str, float] = {}
    for item in (accept or "").split(","):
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
        weights[media.lower()] = max(weights.get(media.lower(), 0.0), q)
    wanted = weights.get(specific, 0.0)
    if wanted > 0 and wanted >= weights.get("application/json", 0.0):
        return specific
    return "application/json"


def server_card(mcp, remote_url: str) -> dict:
    """Build the Server Card for one Streamable HTTP endpoint from the live server metadata."""
    card = {
        "$schema": SERVER_CARD_SCHEMA,
        "name": SERVER_CARD_NAME,
        "version": getattr(mcp, "version", None) or __version__,
        "description": mcp.description,
        "title": mcp.title,
        "websiteUrl": mcp.website_url,
        "repository": {"url": "https://github.com/SuperagenticAI/agenteng", "source": "github"},
        "remotes": [
            {
                "type": "streamable-http",
                "url": remote_url,
                "supportedProtocolVersions": list(SUPPORTED_PROTOCOL_VERSIONS),
            }
        ],
    }
    return {key: value for key, value in card.items() if value not in (None, "")}


def ai_catalog(server_card_url: str) -> dict:
    """AI Catalog with one entry pointing at the Server Card (discovery.md, well-known URI)."""
    return {
        "specVersion": "1.0",
        "entries": [
            {
                "identifier": AI_CATALOG_IDENTIFIER,
                "type": SERVER_CARD_MEDIA_TYPE,
                "url": server_card_url,
            }
        ],
    }
