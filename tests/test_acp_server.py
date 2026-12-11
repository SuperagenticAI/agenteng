"""Tests for AgentEng ACP 1.1 Agent (stdio + hosted Streamable HTTP /acp)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import acp
import httpx
import pytest

from agenteng.acp_server import ACP_CONNECTION_HEADER, AgentEngAcpAgent
from agenteng.server import create_app


class _CollectorClient(acp.Client):
    def __init__(self) -> None:
        self.chunks: list[str] = []

    async def session_update(self, session_id: str, update, **kwargs) -> None:
        content = getattr(update, "content", None)
        text = getattr(content, "text", None)
        if isinstance(text, str):
            self.chunks.append(text)

    async def request_permission(self, options, session_id, tool_call, **kwargs):
        raise AssertionError("Read-only AgentEng ACP agent never requests permissions")


@pytest.mark.asyncio
async def test_acp_agent_slash_commands_and_natural_language(service):
    agent = AgentEngAcpAgent(service)
    received: list[str] = []

    class _FakeConn:
        async def session_update(self, session_id: str, update) -> None:
            received.append(update.content.text)

    agent.on_connect(_FakeConn())
    init = await agent.initialize(protocol_version=acp.PROTOCOL_VERSION)
    assert init.agent_info.name == "agenteng"
    sess = await agent.new_session(cwd="/tmp")
    assert sess.session_id.startswith("ae-")

    for cmd, expected in (
        ("/help", "/london-2027"),
        ("/london-2027", "Crowne Plaza London Docklands"),
        ("/speakers", "Daniela Petruzalek"),
        ("Who is speaking at London 2027?", "Alex McLeman"),
        ("Who is speaking at London 2027?", "Mike Darlington"),
        ("Who is speaking at London 2027?", "Dmytro Yaroshenko"),
        ("/tickets", "https://luma.com/agentenglondon2027"),
        ("/updates", "London 2027"),
        ("/disciplines", "17 agent-engineering disciplines"),
        ("/learn goal", "Goal"),
        ("Where is London 2027?", "Crowne Plaza London Docklands"),
    ):
        received.clear()
        resp = await agent.prompt(
            prompt=[acp.schema.TextContentBlock(type="text", text=cmd)],
            session_id=sess.session_id,
        )
        assert resp.stop_reason == "end_turn"
        assert received and expected in received[0], (cmd, received)


@pytest.mark.asyncio
async def test_acp_hosted_http_endpoint(service):
    app = create_app(service)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://localhost",
        ) as http,
    ):
        health = (await http.get("/health")).json()
        assert health["acp_enabled"] is True

        init_resp = await http.post(
            "/acp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": acp.PROTOCOL_VERSION, "clientCapabilities": {}},
            },
        )
        assert init_resp.status_code == 200
        conn_id = init_resp.headers.get(ACP_CONNECTION_HEADER)
        assert conn_id
        assert init_resp.json()["result"]["agentInfo"]["name"] == "agenteng"

        # Invalid JSON returns 400 cleanly.
        bad = await http.post(
            "/acp", content=b"{not-json", headers={"Content-Type": "application/json"}
        )
        assert bad.status_code == 400

        # Graceful connection teardown via DELETE /acp.
        deleted = await http.delete("/acp", headers={ACP_CONNECTION_HEADER: conn_id})
        assert deleted.status_code in {200, 202, 204}

        # Well-known ACP discovery document.
        disc = await http.get("/.well-known/acp.json")
        assert disc.status_code == 200
        assert "max-age=300" in disc.headers["cache-control"]
        assert disc.json()["endpoints"]["streamable_http"] == "https://acp.agentengineering.world"

        # Dedicated acp.agentengineering.world host routes POST / directly to ACP.
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://acp.agentengineering.world",
        ) as acp_http:
            root_init = await acp_http.post(
                "/",
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": acp.PROTOCOL_VERSION, "clientCapabilities": {}},
                },
            )
            assert root_init.status_code == 200
            root_conn = root_init.headers.get(ACP_CONNECTION_HEADER)
            assert root_conn
            assert root_init.json()["result"]["agentInfo"]["name"] == "agenteng"
            root_del = await acp_http.delete("/", headers={ACP_CONNECTION_HEADER: root_conn})
            assert root_del.status_code in {200, 202, 204}


@pytest.mark.asyncio
async def test_acp_stdio_agent_end_to_end():
    env = {**os.environ, "PYTHONPATH": str(Path("src").resolve()), "PYTHONDONTWRITEBYTECODE": "1"}
    client = _CollectorClient()
    async with acp.spawn_agent_process(
        client,
        sys.executable,
        "-m",
        "agenteng",
        "acp",
        env=env,
    ) as (conn, _proc):
        init = await conn.initialize(protocol_version=acp.PROTOCOL_VERSION)
        assert init.agent_info.name == "agenteng"
        sess = await conn.new_session(cwd=os.getcwd(), mcp_servers=[])
        resp = await conn.prompt(
            prompt=[acp.schema.TextContentBlock(type="text", text="/tickets")],
            session_id=sess.session_id,
        )
        assert resp.stop_reason == "end_turn"
        joined = "\n".join(client.chunks)
        assert "https://luma.com/agentenglondon2027" in joined
