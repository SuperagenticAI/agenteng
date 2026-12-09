"""Hardening and A2A 1.0 SDK client tests for both JSONRPC and HTTP+JSON bindings."""

from __future__ import annotations

import httpx
import pytest
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import Message, Part, Role, SendMessageRequest
from google.protobuf.struct_pb2 import Value
from google.protobuf.json_format import ParseDict

from agenteng import __version__
from agenteng.server import create_app
from agenteng.verify import check_card


def _rpc_payload(parts, msg_id="m1", method="SendMessage"):
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "method": method,
        "params": {
            "message": {
                "messageId": msg_id,
                "role": "ROLE_USER",
                "parts": parts,
            }
        },
    }


@pytest.mark.asyncio
async def test_agent_card_discovery_alias_and_verify(service):
    app = create_app(service)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://localhost"
        ) as client,
    ):
        canonical = await client.get("/.well-known/agent-card.json")
        alias = await client.get("/.well-known/agent.json")
        assert canonical.status_code == 200
        assert alias.status_code == 200
        assert canonical.json() == alias.json()
        assert "max-age=300" in canonical.headers["cache-control"]
        assert "max-age=300" in alias.headers["cache-control"]

        card = canonical.json()
        assert card["version"] == __version__
        assert card["iconUrl"] == "https://agentengineering.world/favicon.png"
        bindings = [i["protocolBinding"] for i in card["supportedInterfaces"]]
        assert bindings == ["JSONRPC", "HTTP+JSON"]
        assert all(i["protocolVersion"] == "1.0" for i in card["supportedInterfaces"])
        skill_ids = {s["id"] for s in card["skills"]}
        assert "agenteng-updates" in skill_ids
        learn_skill = next(s for s in card["skills"] if s["id"] == "agenteng-learn")
        assert "goal" in learn_skill["description"]

        # Our own verify command accepts the published card with zero blocking failures.
        report = check_card(canonical.content)
        assert report["verdict"] == "pass"

        health = (await client.get("/health")).json()
        assert health["a2a_protocol_version"] == "1.0"
        assert health["a2a_bindings"] == ["JSONRPC", "HTTP+JSON"]


@pytest.mark.asyncio
async def test_official_a2a_sdk_client_jsonrpc_and_rest(service):
    app = create_app(service)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://localhost") as http,
    ):
        resolver = A2ACardResolver(httpx_client=http, base_url="http://localhost")
        card = await resolver.get_agent_card()
        assert card.version == __version__
        assert len(card.supported_interfaces) == 2

        # Override interface URLs to http://localhost for in-process ASGI transport testing.
        card.supported_interfaces[0].url = "http://localhost/"
        card.supported_interfaces[1].url = "http://localhost/a2a"

        for transport in ("JSONRPC", "HTTP+JSON"):
            factory = ClientFactory(
                ClientConfig(
                    streaming=False,
                    httpx_client=http,
                    supported_protocol_bindings=[transport],
                )
            )
            client = factory.create(card)
            req = SendMessageRequest(
                message=Message(
                    message_id=f"sdk-{transport}",
                    role=Role.ROLE_USER,
                    parts=[
                        Part(
                            data=ParseDict({"operation": "updates"}, Value()),
                            media_type="application/json",
                        )
                    ],
                )
            )
            responses = [item async for item in client.send_message(req)]
            assert len(responses) == 1
            reply_msg = responses[0].message
            assert reply_msg.role == Role.ROLE_AGENT
            assert len(reply_msg.parts) == 2
            assert reply_msg.parts[0].text


@pytest.mark.asyncio
async def test_a2a_rest_binding_and_no_tenant_catchall(service):
    app = create_app(service)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://localhost",
            headers={"A2A-Version": "1.0", "Content-Type": "application/a2a+json"},
        ) as client,
    ):
        res = await client.post(
            "/a2a/message:send",
            json={
                "message": {
                    "messageId": "rest-1",
                    "role": "ROLE_USER",
                    "parts": [{"text": "When is Agent Engineering London 2027?"}],
                }
            },
        )
        assert res.status_code == 200, res.text
        assert res.headers.get("cache-control") == "no-store"
        body = res.json()
        assert body["message"]["role"] == "ROLE_AGENT"
        assert "2027" in body["message"]["parts"][0]["text"]

        # Multi-tenant catch-all mount must NOT be exposed.
        tenant_probe = await client.post(
            "/arbitrary-tenant/a2a/message:send",
            json={
                "message": {
                    "messageId": "rest-tenant",
                    "role": "ROLE_USER",
                    "parts": [{"text": "hello"}],
                }
            },
        )
        assert tenant_probe.status_code == 404


@pytest.mark.asyncio
async def test_a2a_input_hardening_and_error_isolation(service):
    app = create_app(service)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://localhost",
            headers={"A2A-Version": "1.0"},
        ) as client,
    ):
        # Empty parts rejected
        res = await client.post("/", json=_rpc_payload([], msg_id="empty-parts"))
        assert res.headers.get("cache-control") == "no-store"
        assert res.json()["error"]["code"] == -32602

        # Too many parts rejected
        many = [{"text": "hi"}] * 9
        res = await client.post("/", json=_rpc_payload(many, msg_id="many-parts"))
        assert res.json()["error"]["code"] == -32602

        # Whitespace-only text rejected
        res = await client.post("/", json=_rpc_payload([{"text": "   \n\t  "}], msg_id="blank"))
        assert res.json()["error"]["code"] == -32602

        # Disallowed url / raw parts rejected
        res = await client.post(
            "/", json=_rpc_payload([{"url": "https://example.invalid/a.txt"}], msg_id="url-part")
        )
        assert res.json()["error"]["code"] == -32602

        # Mixed data + text parts rejected
        res = await client.post(
            "/",
            json=_rpc_payload(
                [{"data": {"operation": "events"}}, {"text": "extra"}], msg_id="mixed"
            ),
        )
        assert res.json()["error"]["code"] == -32602

        # PII sentinel in invalid request must never leak in error response
        sentinel = "PRIVATE_A2A_SENTINEL@example.invalid"
        res = await client.post(
            "/",
            json=_rpc_payload(
                [{"data": {"operation": "proposal_submit", "contact_email": sentinel}}],
                msg_id="pii",
            ),
        )
        assert res.json()["error"]["code"] == -32602
        assert sentinel not in res.text

        # Unsupported streaming rejected cleanly
        res = await client.post(
            "/",
            json=_rpc_payload(
                [{"text": "London 2027"}], msg_id="stream", method="SendStreamingMessage"
            ),
        )
        assert "error" in res.json()


@pytest.mark.asyncio
async def test_a2a_internal_error_hides_details(service, monkeypatch):
    app = create_app(service)

    async def boom(*args, **kwargs):
        raise RuntimeError("SECRET_INTERNAL_DB_PATH=/var/private/secret.db")

    monkeypatch.setattr(service, "execute", boom)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://localhost",
            headers={"A2A-Version": "1.0"},
        ) as client,
    ):
        res = await client.post(
            "/", json=_rpc_payload([{"data": {"operation": "events"}}], msg_id="boom")
        )
        body = res.json()
        assert body["error"]["code"] == -32603
        assert "SECRET_INTERNAL_DB_PATH" not in res.text


@pytest.mark.asyncio
async def test_a2a_natural_language_questions_answer_cleanly(service):
    app = create_app(service)
    cases = [
        ("When and where is Agent Engineering London 2027?", "24 February 2027"),
        ("Who is speaking at London 2027?", "Daniela Petruzalek"),
        ("How much are tickets for London 2027 and where do I buy them?", "£99"),
        ("What is Goal Engineering?", "Goal Engineering"),
        ("What MCP tools do you recommend for memory?", "matching listings"),
        ("What is the latest news and updates?", "update(s)"),
        ("When is Agent Engineering San Francisco 2027?", "29 June 2027"),
    ]
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://localhost",
            headers={"A2A-Version": "1.0"},
        ) as client,
    ):
        for idx, (question, expected) in enumerate(cases, 1):
            res = await client.post(
                "/", json=_rpc_payload([{"text": question}], msg_id=f"nl-{idx}")
            )
            assert res.status_code == 200
            body = res.json()
            assert "error" not in body, (question, body)
            answer = body["result"]["message"]["parts"][0]["text"]
            data = body["result"]["message"]["parts"][1]["data"]
            assert data["status"] == "ok", (question, data)
            assert expected in answer, (question, answer)
