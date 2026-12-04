"""Verification Engineering: verify commands, curated discipline, card check and copy guards."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import httpx
import pytest
from click.testing import CliRunner

from agenteng.cli import main
from agenteng.models import Request
from agenteng.output import make_console
from agenteng.render import render_result
from agenteng.service import Service
from agenteng.verify import (
    DESCRIPTION,
    PRINCIPLES,
    card_url,
    check_card,
    fetch_card,
)

ROOT = Path(__file__).resolve().parents[1]
CURATED = ROOT / "scripts" / "curated" / "verification-engineering.json"
# Built from parts so this guard file does not itself contain the names it forbids.
FORBIDDEN = [("super" + n).casefold() for n in ("gauge", "qode", "optix")]
NUMERIC_CLAIM = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|x\b|percent)|\b(?:\d+|ten|twice)\s*times\s+(?:faster|more|fewer)"
    r"|\bproductivit|\bhours?\s+saved",
    re.I,
)


def run(*args):
    result = CliRunner().invoke(main, list(args), env={"AGENTENG_OUTPUT": "json"})
    return result, json.loads(result.output) if result.output.startswith("{") else None


def lookup(**kw):
    return Service().lookup(Request(**kw))


def all_verify_results():
    return [
        lookup(operation="verify"),
        lookup(operation="verify", section="checklist"),
        lookup(operation="verify", section="gates"),
        lookup(operation="verify", section="plan", query="a coding agent that fixes failing tests"),
        lookup(operation="verify", section="a2a", query="https://agent.example"),
        lookup(operation="learn", discipline="verification"),
        lookup(operation="tools", discipline="verification"),
        lookup(operation="disciplines"),
    ]


def test_overview_names_every_command():
    result = lookup(operation="verify")
    assert result.status == "ok"
    assert result.data["discipline"]["id"] == "verification"
    assert result.data["discipline"]["principles"] == PRINCIPLES
    commands = [c["command"] for c in result.data["commands"]]
    assert commands == [
        "agenteng verify",
        "agenteng verify checklist",
        "agenteng verify gates",
        "agenteng verify plan GOAL",
        "agenteng verify a2a URL_OR_FILE",
    ]
    for ref in result.data["references"]:
        assert ref["url"].startswith("https://")


def test_checklist_areas_and_filter():
    full = lookup(operation="verify", section="checklist")
    assert full.status == "ok" and len(full.data["items"]) == 20
    assert {"Safety and permissions", "Release", "Reliability"} <= set(full.data["areas"])
    safety = lookup(operation="verify", section="checklist", topic="safety")
    assert {r["area"] for r in safety.data["items"]} == {"Safety and permissions"}
    missing = lookup(operation="verify", section="checklist", topic="nonsense")
    assert missing.status == "not_found" and missing.data["areas"]


def test_gates_keep_judges_advisory():
    result = lookup(operation="verify", section="gates")
    rows = {r["id"]: r for r in result.data["items"]}
    assert rows["judge"]["kind"] == "advisory" and rows["judge"]["blocks_release"] is False
    assert rows["sign-off"]["kind"] == "decision"
    assert all(r["blocks_release"] for r in rows.values() if r["kind"] == "deterministic")


def test_plan_is_deterministic_and_profiled():
    goal = "a coding agent that fixes failing tests"
    first = lookup(operation="verify", section="plan", query=goal)
    second = lookup(operation="verify", section="plan", query=goal)
    assert first.data == second.data and first.answer == second.answer
    assert [p["id"] for p in first.data["profiles"]] == ["coding-agent"]
    general = lookup(operation="verify", section="plan", query="summarise weekly sales")
    assert general.data["profiles"] == [] and len(general.data["sections"]) == 8
    multi = lookup(
        operation="verify", section="plan", query="multi-agent support with A2A handoffs"
    )
    assert {p["id"] for p in multi.data["profiles"]} == {"support-agent", "multi-agent"}


def test_request_validation():
    with pytest.raises(ValueError):
        Request(operation="verify", section="plan")
    with pytest.raises(ValueError):
        Request(operation="verify", section="a2a")
    with pytest.raises(ValueError):
        Request(operation="verify", section="unknown")
    with pytest.raises(ValueError):
        Request(operation="verify", section="plan", query="x" * 301)


def test_hosted_service_never_fetches_cards():
    result = lookup(operation="verify", section="a2a", query="https://agent.example")
    assert result.status == "unavailable"
    assert "local CLI" in result.answer


def own_card() -> bytes:
    from starlette.testclient import TestClient

    from agenteng.server import create_app

    with TestClient(create_app(), base_url="https://a2a.agentengineering.world") as client:
        return client.get("/.well-known/agent-card.json").content


def test_card_check_passes_own_card_and_flags_problems():
    summary = check_card(own_card())
    assert summary["verdict"] == "pass" and summary["counts"]["fail"] == 0
    assert "agenteng-verify" in summary["skill_ids"]
    assert summary["digest"].startswith("sha256:")
    broken = {
        "name": "x",
        "url": "http://remote.example/",
        "skills": [{"id": "a"}, {"id": "a", "name": "b", "description": "c", "tags": ["t"]}],
    }
    bad = check_card(json.dumps(broken).encode())
    levels = {c["id"]: c["level"] for c in bad["checks"]}
    assert bad["verdict"] == "fail"
    assert levels["required"] == "fail" and levels["interfaces"] == "warn"
    assert (
        levels["https"] == "fail" and levels["skills"] == "fail" and levels["skill-ids"] == "fail"
    )
    assert check_card(b"not json")["verdict"] == "fail"


def test_card_url_rules():
    assert card_url("https://agent.example") == "https://agent.example/.well-known/agent-card.json"
    assert card_url("http://localhost:8000/") == "http://localhost:8000/.well-known/agent-card.json"
    for bad in (
        "http://agent.example",
        "https://user:pw@agent.example",
        "ftp://agent.example",
        "x",
    ):
        with pytest.raises(ValueError):
            card_url(bad)


def test_fetch_card_is_get_only_without_credentials_or_redirects():
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        if request.url.path == "/moved":
            return httpx.Response(302, headers={"location": "https://elsewhere.example/card"})
        if request.url.path == "/big":
            return httpx.Response(200, content=b"x" * (256 * 1024 + 1))
        return httpx.Response(200, content=b"{}")

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    assert fetch_card("https://agent.example/card", client=client) == b"{}"
    with pytest.raises(ValueError, match="redirects"):
        fetch_card("https://agent.example/moved", client=client)
    with pytest.raises(ValueError, match="256 KiB"):
        fetch_card("https://agent.example/big", client=client)
    assert all(r.method == "GET" for r in seen)
    assert all("authorization" not in r.headers and "cookie" not in r.headers for r in seen)


def test_cli_verify_commands(tmp_path):
    for args in (["verify"], ["verify", "checklist"], ["verify", "gates"]):
        outcome, body = run(*args)
        assert outcome.exit_code == 0, outcome.output
        assert body["status"] == "ok"
    outcome, body = run("verify", "plan", "a", "retrieval", "agent")
    assert outcome.exit_code == 0 and body["data"]["goal"] == "a retrieval agent"
    card = tmp_path / "card.json"
    card.write_bytes(own_card())
    outcome, body = run("verify", "a2a", str(card))
    assert outcome.exit_code == 0 and body["data"]["verdict"] == "pass"
    card.write_text('{"name": "broken"}')
    outcome, body = run("verify", "a2a", str(card))
    assert outcome.exit_code == 1 and body["data"]["verdict"] == "fail"
    outcome, _ = run("verify", "a2a", "http://agent.example")
    assert outcome.exit_code != 0 and "HTTPS" in outcome.output


def test_rich_output_renders_each_command(tmp_path):
    results = all_verify_results()[:4]
    results.append(Service().result("card", {**check_card(own_card()), "target": "card.json"}))
    for result in results:
        console = make_console(record=True, width=120)
        render_result(result, "verify", console)
        text = console.export_text()
        assert text.strip()
        assert "\N{EM DASH}" not in text


def test_discipline_is_curated_with_no_tool_listings():
    curated = json.loads(CURATED.read_text())
    assert curated["description"] == DESCRIPTION and curated["principles"] == PRINCIPLES
    assert "retire" in curated["_note"].casefold()
    rows = {d["id"]: d for d in lookup(operation="disciplines").data["items"]}
    row = rows["verification"]
    assert row["principles"] == PRINCIPLES and row["note"] == "no tool listings yet"
    assert "origin" not in row
    tools = lookup(operation="tools", discipline="verification")
    assert tools.status == "ok" and tools.data["total"] == 0
    assert "agenteng tools --discipline eval" in tools.answer
    learn = lookup(operation="learn", discipline="verification")
    assert learn.status == "ok" and learn.data["discipline"]["principles"] == PRINCIPLES
    exporter = (ROOT / "scripts" / "export-website.mjs").read_text()
    assert "verification-engineering.json" in exporter and "retire it" in exporter


def test_ask_routes_verification_questions():
    assert (
        lookup(operation="ask", query="What is verification engineering?").data["discipline"]["id"]
        == "verification"
    )
    gates = lookup(operation="ask", query="What release gates should an agent pass?")
    assert gates.data["items"][0]["id"] == "regression"
    checklist = lookup(operation="ask", query="production readiness checklist")
    assert checklist.data["items"][0]["area"] == "Scope"
    learn = lookup(operation="ask", query="learn verification practices")
    assert learn.data["discipline"]["id"] == "verification"


def test_protocols_expose_verify():
    from agenteng.server import create_app

    async def go():
        app = create_app(Service())
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://localhost"
            ) as client,
        ):
            rest = (
                await client.post("/v1/query", json={"operation": "verify", "section": "gates"})
            ).json()
            payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "SendMessage",
                "params": {
                    "message": {
                        "messageId": "verify",
                        "role": "ROLE_USER",
                        "parts": [{"data": {"operation": "verify", "section": "checklist"}}],
                    }
                },
            }
            a2a = (await client.post("/", json=payload, headers={"A2A-Version": "1.0"})).json()
            from mcp import ClientSession
            from mcp.client.streamable_http import streamable_http_client

            async with streamable_http_client("http://localhost/mcp/", http_client=client) as (
                read,
                write,
                _,
            ):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    called = await session.call_tool(
                        "agenteng",
                        {
                            "request": {
                                "operation": "verify",
                                "section": "plan",
                                "query": "a RAG bot",
                            }
                        },
                    )
            return rest, a2a, called.structuredContent

    rest, a2a, mcp = asyncio.run(go())
    assert mcp["status"] == "ok"
    assert [p["id"] for p in mcp["data"]["profiles"]] == ["retrieval-agent"]
    assert rest["status"] == "ok" and rest["data"]["items"][0]["id"] == "regression"
    data = a2a["result"]["message"]["parts"][1]["data"]
    assert data["status"] == "ok" and len(data["data"]["items"]) == 20


def test_no_vendor_names_em_dashes_or_numeric_claims():
    texts = [
        json.dumps(r.model_dump(mode="json"), ensure_ascii=False) for r in all_verify_results()
    ]
    texts += [
        (ROOT / "docs" / "VERIFY.md").read_text(),
        (ROOT / "docs" / "COMMANDS.md").read_text(),
        CURATED.read_text(),
        (ROOT / "src" / "agenteng" / "data" / "catalogue.json").read_text(),
        *(p.read_text() for p in (ROOT / "src" / "agenteng").rglob("*.py")),
    ]
    for text in texts:
        lowered = text.casefold()
        assert not any(name in lowered for name in FORBIDDEN)
    for text in texts[:11]:
        assert "\N{EM DASH}" not in text
    verify_copy = (ROOT / "src" / "agenteng" / "verify.py").read_text() + CURATED.read_text()
    assert not NUMERIC_CLAIM.search(verify_copy)
    assert not re.search(r"(?m)(?:^|[\s`])ae (?:verify|learn)", texts[8] + texts[9])
