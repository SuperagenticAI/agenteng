"""MCP Server Card (beta extension): opt-in, schema-valid, and no effect on MCP clients."""

import json
from pathlib import Path

import httpx
import jsonschema
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from agenteng.server import create_app
from agenteng.server_card import (
    AI_CATALOG_MEDIA_TYPE,
    SERVER_CARD_ENV,
    SERVER_CARD_MEDIA_TYPE,
    negotiated_media_type,
    server_card_enabled,
)

SCHEMA = json.loads(
    (Path(__file__).parent / "fixtures" / "mcp-server-card.schema.json").read_text()
)


def _client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://localhost")


def test_flag_and_negotiation():
    assert server_card_enabled({}) is False
    assert server_card_enabled({SERVER_CARD_ENV: "1"}) is True
    assert negotiated_media_type(None, SERVER_CARD_MEDIA_TYPE) == "application/json"
    assert negotiated_media_type("*/*", SERVER_CARD_MEDIA_TYPE) == "application/json"
    assert negotiated_media_type(SERVER_CARD_MEDIA_TYPE, SERVER_CARD_MEDIA_TYPE) == (
        SERVER_CARD_MEDIA_TYPE
    )
    assert (
        negotiated_media_type(
            f"{SERVER_CARD_MEDIA_TYPE};q=0.4, application/json", SERVER_CARD_MEDIA_TYPE
        )
        == "application/json"
    )


@pytest.mark.asyncio
async def test_server_card_is_off_by_default(service, monkeypatch):
    monkeypatch.delenv(SERVER_CARD_ENV, raising=False)
    app = create_app(service)
    async with app.router.lifespan_context(app), _client(app) as client:
        assert (await client.get("/mcp/server-card")).status_code in {404, 405, 406}
        assert (await client.get("/.well-known/ai-catalog.json")).status_code == 404
        assert "server_card" not in (await client.get("/.well-known/mcp.json")).json()


@pytest.mark.asyncio
async def test_server_card_matches_schema_and_runtime(service, monkeypatch):
    monkeypatch.setenv(SERVER_CARD_ENV, "1")
    app = create_app(service)
    async with app.router.lifespan_context(app), _client(app) as client:
        plain = await client.get("/mcp/server-card")
        assert plain.status_code == 200
        assert plain.headers["content-type"].startswith("application/json")
        assert "Accept" in plain.headers["vary"]
        card = plain.json()
        jsonschema.validate(card, SCHEMA)
        base = service.settings.public_url
        assert card["remotes"] == [
            {
                "type": "streamable-http",
                "url": f"{base}/mcp",
                "supportedProtocolVersions": ["2026-07-28", "2025-11-25"],
            }
        ]
        assert card["title"] == "Agent Engineering HQ"
        manifest = json.loads(Path("server.json").read_text())
        assert card["name"] == manifest["name"]
        assert card["version"] == manifest["version"]
        assert "tools" not in card and "resources" not in card

        typed = await client.get("/mcp/server-card", headers={"Accept": SERVER_CARD_MEDIA_TYPE})
        assert typed.headers["content-type"].startswith(SERVER_CARD_MEDIA_TYPE)
        assert typed.json() == card

        catalog = await client.get("/.well-known/ai-catalog.json")
        assert catalog.status_code == 200
        entry = catalog.json()["entries"][0]
        assert entry["type"] == SERVER_CARD_MEDIA_TYPE
        assert entry["url"] == f"{base}/mcp/server-card"
        typed_catalog = await client.get(
            "/.well-known/ai-catalog.json", headers={"Accept": AI_CATALOG_MEDIA_TYPE}
        )
        assert typed_catalog.headers["content-type"].startswith(AI_CATALOG_MEDIA_TYPE)

        assert (await client.get("/.well-known/mcp.json")).json()["server_card"] == (
            f"{base}/mcp/server-card"
        )
        assert (await client.get("/server-card")).status_code == 404


@pytest.mark.asyncio
async def test_mcp_host_server_card_and_clients_unaffected(service, monkeypatch):
    from dataclasses import replace

    from agenteng.service import Service

    monkeypatch.setenv(SERVER_CARD_ENV, "1")
    settings = replace(service.settings, extra_allowed_hosts=("mcp.agentengineering.world",))
    app = create_app(Service(settings))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://mcp.agentengineering.world"
        ) as client,
    ):
        card = (await client.get("/server-card")).json()
        jsonschema.validate(card, SCHEMA)
        assert card["remotes"][0]["url"] == "https://mcp.agentengineering.world"

        # 2026-07-28 stateless discovery still works with the card enabled.
        discover = await client.post(
            "/",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "MCP-Protocol-Version": "2026-07-28",
                "Mcp-Method": "server/discover",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "server/discover",
                "params": {
                    "_meta": {
                        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                        "io.modelcontextprotocol/clientCapabilities": {},
                    }
                },
            },
        )
        assert discover.status_code == 200
        result = discover.json()["result"]
        assert result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"] == card["title"]

    # 2025-11-25 clients (initialize handshake) still connect.
    app = create_app(service)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://localhost") as http,
    ):
        legacy = await http.post(
            "/mcp/",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "legacy", "version": "1"},
                },
            },
        )
        assert legacy.status_code == 200, legacy.text
        body = legacy.text
        payload = (
            json.loads(body.split("data: ", 1)[1].splitlines()[0])
            if "data: " in body
            else (legacy.json())
        )
        assert payload["result"]["protocolVersion"] == "2025-11-25"
        async with (
            streamable_http_client("http://localhost/mcp/", http_client=http) as streams,
            ClientSession(streams[0], streams[1]) as session,
        ):
            assert (await session.initialize()).server_info.name == "Agent Engineering HQ"
