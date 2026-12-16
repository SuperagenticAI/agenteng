"""A2A 1.1 RC preview: card media type negotiation and opt-in SendLiveMessage."""

import json

import httpx
import pytest

from agenteng.a2a import CARD_MEDIA_TYPE, LIVE_ENV, card_media_type, live_enabled
from agenteng.server import create_app


def _client(app, version="1.0"):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app),
        base_url="http://localhost",
        headers={"A2A-Version": version},
    )


def _sse(text: str) -> list[dict]:
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


def _message(parts, **extra):
    return {"messageId": "user-1", "role": "ROLE_USER", "parts": parts, **extra}


def test_card_media_type_negotiation_rules():
    assert card_media_type(None) == "application/json"
    assert card_media_type("*/*") == "application/json"
    assert card_media_type("application/json") == "application/json"
    assert card_media_type(CARD_MEDIA_TYPE) == CARD_MEDIA_TYPE
    assert card_media_type(f"{CARD_MEDIA_TYPE}, application/json;q=0.9") == CARD_MEDIA_TYPE
    assert card_media_type(f"{CARD_MEDIA_TYPE};q=0.5, application/json") == "application/json"
    assert card_media_type(f"{CARD_MEDIA_TYPE};q=0") == "application/json"
    assert card_media_type(f"{CARD_MEDIA_TYPE};q=oops") == "application/json"


def test_live_flag_defaults_off():
    assert live_enabled({}) is False
    assert live_enabled({LIVE_ENV: "0"}) is False
    assert live_enabled({LIVE_ENV: "1"}) is True


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/.well-known/agent-card.json", "/.well-known/agent.json"])
async def test_agent_card_content_negotiation(service, path):
    app = create_app(service)
    async with app.router.lifespan_context(app), _client(app) as client:
        plain = await client.get(path)
        assert plain.status_code == 200
        assert plain.headers["content-type"].startswith("application/json")
        assert "accept" in plain.headers["vary"].lower()
        asked = await client.get(path, headers={"Accept": CARD_MEDIA_TYPE})
        assert asked.status_code == 200
        assert asked.headers["content-type"].startswith(CARD_MEDIA_TYPE)
        assert "accept" in asked.headers["vary"].lower()
        assert asked.json() == plain.json()
        assert "max-age=300" in asked.headers["cache-control"]


@pytest.mark.asyncio
async def test_live_is_off_by_default_and_card_is_unchanged(service, monkeypatch):
    monkeypatch.delenv(LIVE_ENV, raising=False)
    app = create_app(service)
    async with app.router.lifespan_context(app), _client(app, "1.1") as client:
        card = (await client.get("/.well-known/agent-card.json")).json()
        assert [i["protocolVersion"] for i in card["supportedInterfaces"]] == ["1.0", "1.0"]
        assert not card["capabilities"].get("streaming")
        assert (await client.get("/health")).json()["a2a_live_preview"] is False
        rpc = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "SendLiveMessage",
            "params": {"sendMessage": {"message": _message([{"text": "venue"}])}},
        }
        assert "error" in (await client.post("/", json=rpc)).json()
        rest = await client.post("/a2a/message:live", json=rpc["params"])
        assert rest.status_code in {404, 405}


@pytest.mark.asyncio
async def test_live_rest_and_jsonrpc_one_shot_reply(service, monkeypatch):
    monkeypatch.setenv(LIVE_ENV, "1")
    app = create_app(service)
    async with app.router.lifespan_context(app), _client(app, "1.1") as client:
        card = (await client.get("/.well-known/agent-card.json")).json()
        interfaces = card["supportedInterfaces"]
        assert [i["protocolVersion"] for i in interfaces] == ["1.0", "1.0", "1.1", "1.1"]
        assert [i["protocolBinding"] for i in interfaces[:2]] == ["JSONRPC", "HTTP+JSON"]
        assert card["capabilities"]["streaming"] is True
        assert (await client.get("/health")).json()["a2a_live_preview"] is True

        direct = (
            await client.post("/v1/query", json={"operation": "events", "upcoming": True})
        ).json()
        request = {
            "sendMessage": {
                "message": _message([{"data": {"operation": "events", "upcoming": True}}])
            }
        }
        rest = await client.post("/a2a/message:live", json=request)
        assert rest.status_code == 200
        assert rest.headers["content-type"].startswith("text/event-stream")
        events = _sse(rest.text)
        assert len(events) == 1
        reply = events[0]["message"]
        assert reply["role"] == "ROLE_AGENT"
        assert reply["parts"][1]["data"] == direct

        rpc = {"jsonrpc": "2.0", "id": "live-1", "method": "SendLiveMessage", "params": request}
        response = await client.post("/", json=rpc)
        assert response.headers["content-type"].startswith("text/event-stream")
        frames = _sse(response.text)
        assert len(frames) == 1
        assert frames[0]["jsonrpc"] == "2.0" and frames[0]["id"] == "live-1"
        assert frames[0]["result"]["message"]["parts"][1]["data"] == direct


@pytest.mark.asyncio
async def test_live_subscribe_and_rejections_use_stream_error(service, monkeypatch):
    monkeypatch.setenv(LIVE_ENV, "1")
    app = create_app(service)
    async with app.router.lifespan_context(app), _client(app, "1.1") as client:
        sub = _sse((await client.post("/a2a/message:live", json={"subscribe": {"id": "t-1"}})).text)
        assert sub == [
            {
                "error": {
                    "code": "NOT_FOUND",
                    "message": sub[0]["error"]["message"],
                    "taskId": "t-1",
                }
            }
        ]
        rpc = {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "SendLiveMessage",
            "params": {"subscribe": {"id": "t-2"}},
        }
        frames = _sse((await client.post("/", json=rpc)).text)
        assert frames[0]["id"] == 7 and frames[0]["result"]["error"]["code"] == "NOT_FOUND"

        bad = {"sendMessage": {"message": _message([{"data": {"operation": "tickets"}}])}}
        err = _sse((await client.post("/a2a/message:live", json=bad)).text)[0]["error"]
        assert err["code"] == "INVALID_ARGUMENT" and err["referenceId"] == "user-1"

        follow_up = {"sendMessage": {"message": _message([{"text": "venue"}], taskId="t-3")}}
        err = _sse((await client.post("/a2a/message:live", json=follow_up)).text)[0]["error"]
        assert err["code"] == "NOT_FOUND" and err["taskId"] == "t-3"

        unknown = _sse((await client.post("/a2a/message:live", json={"other": {}})).text)
        assert unknown[0]["error"]["code"] == "INVALID_ARGUMENT"

        not_json = await client.post("/a2a/message:live", content=b"nope")
        assert not_json.status_code == 400

        assert (await client.post("/a2a/message:live", content=b"x" * 65537)).status_code == 413


@pytest.mark.asyncio
async def test_live_requires_a2a_version_1_1(service, monkeypatch):
    monkeypatch.setenv(LIVE_ENV, "1")
    app = create_app(service)
    request = {"sendMessage": {"message": _message([{"text": "venue"}])}}
    async with app.router.lifespan_context(app), _client(app, "1.0") as client:
        rest = await client.post("/a2a/message:live", json=request)
        assert rest.status_code == 400
        detail = rest.json()["error"]["details"][0]
        assert detail["reason"] == "VERSION_NOT_SUPPORTED"
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "SendLiveMessage", "params": request}
        assert (await client.post("/", json=rpc)).json()["error"]["code"] == -32009
        query = await client.post(
            "/a2a/message:live?A2A-Version=1.1", json=request, headers={"A2A-Version": ""}
        )
        assert query.status_code == 200


@pytest.mark.asyncio
async def test_live_on_keeps_a2a_1_0_clients_working(service, monkeypatch):
    monkeypatch.setenv(LIVE_ENV, "1")
    app = create_app(service)
    async with app.router.lifespan_context(app), _client(app, "1.0") as client:
        payload = {
            "jsonrpc": "2.0",
            "id": "t",
            "method": "SendMessage",
            "params": {"message": _message([{"data": {"operation": "events", "upcoming": True}}])},
        }
        data = (await client.post("/", json=payload)).json()
        assert "error" not in data, data
        assert data["result"]["message"]["parts"][1]["data"]["status"] == "ok"
        rest = await client.post(
            "/a2a/message:send",
            json={"message": _message([{"text": "venue"}])},
        )
        assert rest.status_code == 200, rest.text
        assert rest.json()["message"]["role"] == "ROLE_AGENT"
        # The card now declares streaming (required by the RC for SendLiveMessage), so the
        # SDK's 1.0 SendStreamingMessage must work too.
        stream = await client.post(
            "/a2a/message:stream",
            json={"message": _message([{"text": "venue"}])},
        )
        assert stream.status_code == 200, stream.text
        streamed = _sse(stream.text)
        assert streamed and streamed[-1]["message"]["role"] == "ROLE_AGENT"
        payload["params"]["message"]["parts"] = [{"data": {"operation": "tickets"}}]
        assert (await client.post("/", json=payload)).json()["error"]["code"] == -32602
