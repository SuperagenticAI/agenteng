"""Site edition flags, Goal Engineering, the verify a2a default and agent-friendly CLI output."""

from __future__ import annotations

import json

import pytest
from click.testing import CliRunner

from agenteng.cli import main


def run(*args, env=None):
    return CliRunner().invoke(main, list(args), env={"AGENTENG_OUTPUT": "json", **(env or {})})


def data(*args):
    result = run(*args)
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


@pytest.mark.parametrize(
    ("args", "operation_id"),
    [
        (("venue", "--london-2027"), "agenteng-london-2027"),
        (("tickets", "--london-2027"), "agenteng-london-2027"),
        (("about", "--london-2027"), "agenteng-london-2027"),
        (("participate", "--london-2027"), "agenteng-london-2027"),
        (("venue", "--london-2026"), "agenteng-london-2026"),
    ],
)
def test_edition_flags(args, operation_id):
    payload = data(*args)
    record = payload["data"][0] if isinstance(payload["data"], list) else payload["data"]
    assert (record.get("event_id") or record.get("id")) == operation_id


def test_london_2027_venue_tickets_and_speaking_policy():
    venue = data("venue", "--london-2027")
    assert "Crowne Plaza London Docklands" in venue["answer"]
    assert "Everyman" not in json.dumps(venue)
    tickets = data("tickets", "--london-2027")
    assert [o["amount"] for o in tickets["data"]["published_offers"]] == [99, 199, 249]
    assert tickets["data"]["registration_url"] == "https://luma.com/agentenglondon2027"
    speak = data("participate", "--london-2027")
    assert "Speaking is by invitation" in speak["answer"]
    assert speak["data"]["speaker_submission_status"] == "invited_only"
    plain = data("participate")
    assert "event_id" not in plain["data"]
    missing = run("participate", "nope")
    assert missing.exit_code == 3


def test_goal_engineering_is_accepted():
    tools = data("tools", "--discipline", "goal")
    assert tools["status"] == "ok" and tools["data"]["total"] == 0
    learn = data("learn", "goal")
    assert "Goal Engineering" in learn["answer"]
    ids = [d["id"] for d in data("disciplines")["data"]["items"]]
    assert ids[-5:] == ["factory", "frontier", "goal", "decision", "verification"]


def test_verify_a2a_without_target_uses_public_agent(monkeypatch):
    seen = []

    def fake_fetch(url, **kwargs):
        seen.append(url)
        raise ValueError("stop here")

    monkeypatch.setattr("agenteng.verify.fetch_card", fake_fetch)
    result = run("verify", "a2a")
    assert result.exit_code != 0
    assert seen == ["https://a2a.agentengineering.world/.well-known/agent-card.json"]


def test_capabilities_describes_commands_and_schemas():
    payload = json.loads(run("capabilities").stdout)
    names = {c["name"] for c in payload["commands"]}
    assert {"events", "venue", "verify", "capabilities"} <= names
    assert set(payload["exit_codes"]) == {"0", "1", "2", "3", "130"}
    schema = json.loads(run("capabilities", "--schema").stdout)
    assert "Result" in schema["schemas"] and "Request" in schema["schemas"]


def test_json_after_command_and_fields():
    after = json.loads(run("events", "--json").stdout)
    assert after["status"] == "ok"
    trimmed = json.loads(run("events", "--fields", "answer,data").stdout)
    assert set(trimmed) == {"answer", "data"}
    bad = run("--fields", "nope", "events")
    assert bad.exit_code == 2


def test_json_errors_on_stderr_for_agents():
    result = run("nosuch", "--json")
    assert result.exit_code == 2
    error = json.loads(result.stderr)["error"]
    assert error["code"] == "usage_error" and error["exit_code"] == 2
    assert "capabilities" in error["hint"]
    plain = CliRunner().invoke(main, ["nosuch"], env={"AGENTENG_OUTPUT": "text"})
    assert plain.exit_code == 2 and "No such command" in plain.stderr
    assert not plain.stderr.lstrip().startswith("{")


def test_agent_environment_selects_json(monkeypatch):
    monkeypatch.delenv("AGENTENG_OUTPUT", raising=False)
    monkeypatch.setenv("CLAUDECODE", "1")
    result = CliRunner().invoke(main, ["events"])
    assert result.exit_code == 0
    assert json.loads(result.stdout)["status"] == "ok"
    monkeypatch.setenv("AGENTENG_AGENT", "0")
    # Opting out restores the usual non-terminal JSON default only when piped; exit stays 0.
    assert CliRunner().invoke(main, ["events"]).exit_code == 0
    bad = CliRunner().invoke(main, ["nosuch"])
    assert bad.exit_code == 2
