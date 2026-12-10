"""Tests for Phase 1, 2, and 3 MCP 2026-07-28 (SDK v2) upgrades."""

from __future__ import annotations

import json
from dataclasses import replace

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from pathlib import Path

from agenteng.config import Settings
from agenteng.mcp import (
    MCP_APP_MIME,
    STATIC_RESOURCE_URIS,
    UI_DISCIPLINES_BOARD,
    UI_LONDON_2027_CARD,
    create_mcp,
    publish_catalogue_updates,
)
from agenteng.models import Request
from agenteng.server import LimitsMiddleware, create_app
from agenteng.service import Service


@pytest.mark.asyncio
async def test_mcp_v2_tools_resources_prompts_and_no_slash_endpoint(service):
    app = create_app(service)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://localhost",
            follow_redirects=False,
        ) as http,
    ):
        # Decentralized MCP discovery document.
        disc = await http.get("/.well-known/mcp.json")
        assert disc.status_code == 200
        assert "max-age=300" in disc.headers["cache-control"]
        disc_json = disc.json()
        assert disc_json["name"] == "Agent Engineering HQ"
        assert disc_json["capabilities"]["resources"] is True
        assert disc_json["capabilities"]["prompts"] is True
        assert disc_json["capabilities"]["subscriptions"] is True

        # POST /mcp (without trailing slash) works directly with HTTP 200, no 307 redirect.
        # In MCP 2026-07-28, `server/discover` is the stateless discovery method.
        discover_probe = await http.post(
            "/mcp",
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
        assert discover_probe.status_code == 200
        discover_result = discover_probe.json()["result"]
        assert discover_result["supportedVersions"] == ["2026-07-28"]
        assert discover_result["cacheScope"] == "public"
        assert discover_result["ttlMs"] == 300000
        assert discover_result["capabilities"]["resources"]["subscribe"] is True
        assert (
            discover_result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"]
            == "Agent Engineering HQ"
        )

        # Full MCP client session against /mcp (no trailing slash, no redirects).
        async with (
            streamable_http_client("http://localhost/mcp", http_client=http) as (read, write),
            ClientSession(read, write) as session,
        ):
            init = await session.initialize()
            assert init.server_info.name == "Agent Engineering HQ"

            # All 8 tools are read-only and carry structured output schemas.
            tools = (await session.list_tools()).tools
            tool_map = {t.name: t for t in tools}
            assert {
                "agenteng",
                "get_conference_overview",
                "get_updates",
                "list_speakers",
                "get_tickets",
                "search_agenteng",
                "explore_tools",
                "learn_discipline",
            } <= set(tool_map)
            for t in tools:
                assert t.annotations.read_only_hint is True
                assert t.output_schema

            # Focused tools return live London 2027 facts.
            overview = await session.call_tool(
                "get_conference_overview", {"event_id": "agenteng-london-2027"}
            )
            assert not overview.is_error
            assert "Crowne Plaza London Docklands" in overview.structured_content["answer"]

            tickets = await session.call_tool("get_tickets", {"event_id": "agenteng-london-2027"})
            assert not tickets.is_error
            assert (
                tickets.structured_content["data"]["registration_url"]
                == "https://luma.com/agentenglondon2027"
            )

            speakers = await session.call_tool(
                "list_speakers", {"event_id": "agenteng-london-2027"}
            )
            assert not speakers.is_error
            speaker_names = {s["name"] for s in speakers.structured_content["data"]}
            assert {
                "Daniela Petruzalek",
                "Sultan Al Awar",
                "Sergey Ignatov",
                "Xiaowei Zhu",
                "David Asamu",
            } <= (speaker_names)

            updates = await session.call_tool(
                "get_updates", {"event_id": "agenteng-london-2027", "limit": 10}
            )
            assert not updates.is_error
            assert updates.structured_content["data"]["count"] >= 5
            kinds = {u["kind"] for u in updates.structured_content["data"]["updates"]}
            assert {"registration", "speaker_announcement"} <= kinds

            # Goal Engineering (17th discipline) is accessible.
            goal_learn = await session.call_tool("learn_discipline", {"discipline": "goal"})
            assert not goal_learn.is_error
            assert "Goal" in goal_learn.structured_content["answer"]

            # Static MCP Resources + Resource Templates.
            resources = (await session.list_resources()).resources
            res_uris = {str(r.uri) for r in resources}
            assert set(STATIC_RESOURCE_URIS) <= res_uris

            templates = (await session.list_resource_templates()).resource_templates
            tpl_uris = {t.uri_template for t in templates}
            assert {
                "agenteng://disciplines/{discipline_id}",
                "agenteng://events/{event_id}",
                "agenteng://tools/{tool_id}",
            } <= tpl_uris

            # Read a static resource and a templated resource.
            london_res = await session.read_resource("agenteng://london-2027/tickets")
            london_payload = json.loads(london_res.contents[0].text)
            assert (
                london_payload["data"]["registration_url"] == "https://luma.com/agentenglondon2027"
            )

            updates_res = await session.read_resource("agenteng://updates")
            updates_payload = json.loads(updates_res.contents[0].text)
            assert updates_payload["data"]["count"] > 0

            disc_res = await session.read_resource("agenteng://disciplines/harness")
            disc_payload = json.loads(disc_res.contents[0].text)
            assert disc_payload["status"] == "ok"

            # MCP Prompts.
            prompts = (await session.list_prompts()).prompts
            prompt_names = {p.name for p in prompts}
            assert {
                "london_2027_brief",
                "whats_new",
                "convince_my_manager",
                "learn_discipline_guide",
            } <= prompt_names

            brief = await session.get_prompt("london_2027_brief", {})
            assert "agenteng-london-2027" in brief.messages[0].content.text

            mgr = await session.get_prompt("convince_my_manager", {"role": "Staff Engineer"})
            assert "Staff Engineer" in mgr.messages[0].content.text


@pytest.mark.asyncio
async def test_per_client_rate_limit_isolates_noisy_clients():
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def ok(request):
        return JSONResponse({"ok": True})

    app = LimitsMiddleware(
        Starlette(routes=[Route("/", ok, methods=["POST"])]),
        per_minute=10,
        per_client_per_minute=2,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://localhost"
    ) as client:
        assert (await client.post("/", headers={"X-Forwarded-For": "1.1.1.1"})).status_code == 200
        assert (await client.post("/", headers={"X-Forwarded-For": "1.1.1.1"})).status_code == 200
        # Client 1.1.1.1 is throttled, but client 2.2.2.2 is unaffected.
        assert (await client.post("/", headers={"X-Forwarded-For": "1.1.1.1"})).status_code == 429
        assert (await client.post("/", headers={"X-Forwarded-For": "2.2.2.2"})).status_code == 200


@pytest.mark.asyncio
async def test_live_etag_catalogue_refresh_and_subscription_publish(service):
    original_json = service.catalogue.model_dump_json()
    updated_cat = service.catalogue.model_copy(
        update={"version": "website-live-test", "source_hash": "livehash123456"}
    )
    updated_json = updated_cat.model_dump_json()

    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if request.headers.get("if-none-match") == '"etag-v2"':
            return httpx.Response(304)
        if calls["n"] == 1:
            return httpx.Response(
                200,
                content=updated_json.encode(),
                headers={"ETag": '"etag-v2"', "Content-Type": "application/json"},
            )
        return httpx.Response(500)

    settings = replace(Settings(), catalogue_url="https://agentengineering.world/catalogue.json")
    live_service = Service(settings, catalogue=service.catalogue)
    mcp = create_mcp(live_service)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        # First fetch swaps in the updated catalogue and stores the ETag.
        assert await live_service.refresh_catalogue_from_url(client=mock_client) is True
        assert live_service.catalogue.version == "website-live-test"
        # Second fetch gets 304 Not Modified and does not reload.
        assert await live_service.refresh_catalogue_from_url(client=mock_client) is False

    # Publishing catalogue updates onto the MCP SubscriptionBus succeeds cleanly.
    await publish_catalogue_updates(mcp)
    assert original_json != updated_json

    # Updates operation works with since filter directly on Service.
    filtered = live_service.lookup(Request(operation="updates", since="2099-01-01"))
    assert filtered.data["count"] == 0


@pytest.mark.asyncio
async def test_mcp_subdomain_routing_engagement_tools_and_ui_apps(service):
    app = create_app(service)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://mcp.agentengineering.world",
            follow_redirects=False,
        ) as mcp_host_http,
    ):
        # POST / on mcp.agentengineering.world routes directly to MCP (like mcp.stripe.com).
        root_discover = await mcp_host_http.post(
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
        assert root_discover.status_code == 200
        assert root_discover.json()["result"]["supportedVersions"] == ["2026-07-28"]

        async with (
            streamable_http_client(
                "http://mcp.agentengineering.world/mcp", http_client=mcp_host_http
            ) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()

            # Zero-PII engagement tools.
            pitch = await session.call_tool(
                "draft_speaker_pitch",
                {
                    "topic": "Deterministic sandbox harnesses for coding agents",
                    "discipline": "harness",
                    "building_summary": "Running 10k isolated tool sandboxes per day",
                },
            )
            assert not pitch.is_error
            assert pitch.structured_content["data"]["stored_on_server"] is False
            assert pitch.structured_content["data"]["recipient"] == "events@agentengineering.world"
            assert (
                "mailto:events@agentengineering.world"
                in pitch.structured_content["data"]["mailto_url"]
            )

            kit = await session.call_tool(
                "prepare_attendance_kit",
                {"role": "Principal Engineer", "event_id": "agenteng-london-2027"},
            )
            assert not kit.is_error
            kit_data = kit.structured_content["data"]
            assert kit_data["stored_on_server"] is False
            assert "utm_source=agenteng-mcp" in kit_data["registration_url"]
            assert "Principal Engineer" in kit_data["manager_approval_draft"]
            assert kit_data["calendar_ics_url"].endswith("agenteng-london-2027.ics")

            # MCP Apps (`ui://`, text/html;profile=mcp-app) resources.
            resources = {str(r.uri): r for r in (await session.list_resources()).resources}
            assert resources[UI_LONDON_2027_CARD].mime_type == MCP_APP_MIME
            assert resources[UI_DISCIPLINES_BOARD].mime_type == MCP_APP_MIME

            card_res = await session.read_resource(UI_LONDON_2027_CARD)
            card_html = card_res.contents[0].text
            assert "Crowne Plaza London Docklands" in card_html
            assert "utm_source=agenteng-mcp" in card_html

            board_res = await session.read_resource(UI_DISCIPLINES_BOARD)
            board_html = board_res.contents[0].text
            assert "17 Agent Engineering Disciplines" in board_html
            assert "Goal Engineering" in board_html

            # Read-only MCP Code Mode composes multiple lookups in 1 round-trip.
            cm = await session.call_tool(
                "code_mode",
                {
                    "code": (
                        "spks = speakers('agenteng-london-2027')\n"
                        "t = tickets('agenteng-london-2027')\n"
                        "{'companies': [s['company'] for s in spks], 'luma': t['registration_url']}"
                    )
                },
            )
            assert not cm.is_error
            cm_data = cm.structured_content["data"]["result"]
            assert cm_data["luma"] == "https://luma.com/agentenglondon2027"
            assert {"Google", "Databricks", "JetBrains", "AWS"} <= set(cm_data["companies"])

            # Code Mode sandbox blocks OS/file access cleanly.
            blocked = await session.call_tool("code_mode", {"code": "open('/etc/passwd').read()"})
            assert not blocked.is_error
            assert blocked.structured_content["status"] == "error"

    # Official MCP Registry server.json is valid JSON with expected namespace.
    manifest = json.loads(Path("server.json").read_text())
    assert manifest["name"] == "world.agentengineering/agenteng"
    assert manifest["remotes"][0]["type"] == "streamable-http"
