"""Factory and decision commands: local-only files, deterministic routing, no network."""

from __future__ import annotations

import json
import os

import httpx
import pytest
from click.testing import CliRunner

from agenteng.cli import main
from agenteng.decision import route
from agenteng.factory import FactoryError, init, load_config
from agenteng.models import Request


def run(tmp_path, *args):
    runner = CliRunner(env={"AGENTENG_OUTPUT": "json", "AGENTENG_CONFIG_DIR": str(tmp_path)})
    outcome = runner.invoke(main, list(args))
    body = json.loads(outcome.output) if outcome.output.startswith("{") else None
    return outcome, body


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("factory and decision commands must not make network calls")

    monkeypatch.setattr(httpx, "get", refuse)
    monkeypatch.setattr(httpx, "post", refuse)
    monkeypatch.setattr(httpx.Client, "send", refuse)


def test_init_without_directory_is_a_dry_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    outcome, body = run(tmp_path, "factory", "init")
    assert outcome.exit_code == 0
    assert body["data"]["dry_run"] is True
    assert body["data"]["roles"] == ["planner", "coder", "reviewer"]
    assert sorted(os.listdir(tmp_path)) == []


def test_init_up_status_logs_round_trip(tmp_path):
    root = tmp_path / "f"
    outcome, body = run(tmp_path, "factory", "init", str(root))
    assert outcome.exit_code == 0, outcome.output
    assert (root / "factory.yaml").is_file() and (root / "specs" / "spec-1.md").is_file()
    assert [r["id"] for r in load_config(root)["roles"]] == ["planner", "coder", "reviewer"]
    assert "No agents were started" in body["answer"]

    outcome, body = run(tmp_path, "factory", "status", str(root))
    assert outcome.exit_code == 0 and body["data"]["up"] is False
    assert body["data"]["specs"] == [{"id": "spec-1", "status": "todo", "file": "specs/spec-1.md"}]

    outcome, body = run(tmp_path, "factory", "up", str(root))
    assert outcome.exit_code == 0
    assert body["data"]["roles"] == {"planner": "ready", "coder": "ready", "reviewer": "ready"}
    assert "no agents were started" in body["answer"]

    (root / "specs" / "spec-12.md").write_text("status: coding\n# spec-12\n")
    with (root / ".agenteng-factory" / "log.jsonl").open("a") as log:
        log.write(json.dumps({"role": "planner", "event": "spec-12 -> 4 tasks"}) + "\n")
        log.write("not json\n")
    outcome, body = run(tmp_path, "factory", "status", str(root))
    assert body["answer"].startswith("3 roles up.")
    assert {"id": "spec-12", "status": "coding", "file": "specs/spec-12.md"} in body["data"][
        "specs"
    ]

    outcome, body = run(tmp_path, "factory", "logs", str(root), "--limit", "2")
    assert outcome.exit_code == 0
    assert body["data"]["entries"] == [
        {"role": "planner", "event": "spec-12 -> 4 tasks"},
        {"event": "not json"},
    ]


def test_init_never_overwrites_without_force(tmp_path):
    root = tmp_path / "f"
    init(root)
    (root / "factory.yaml").write_text("version: 1\nroles:\n  - id: mine\n")
    outcome, body = run(tmp_path, "factory", "init", str(root))
    assert outcome.exit_code == 1
    assert load_config(root)["roles"] == [{"id": "mine"}]
    outcome, body = run(tmp_path, "factory", "init", str(root), "--force")
    assert outcome.exit_code == 0
    assert str(root / "factory.yaml") in body["data"]["overwritten"]
    assert len(load_config(root)["roles"]) == 3


def test_init_refuses_symlinks_and_files(tmp_path):
    target = tmp_path / "elsewhere.txt"
    target.write_text("keep")
    root = tmp_path / "f"
    root.mkdir()
    (root / "factory.yaml").symlink_to(target)
    with pytest.raises(FactoryError):
        init(root, force=True)
    assert target.read_text() == "keep"
    with pytest.raises(FactoryError):
        init(target)


def test_missing_factory_is_not_found(tmp_path):
    for command in ("up", "status", "logs"):
        outcome, body = run(tmp_path, "factory", command, str(tmp_path / "none"))
        assert outcome.exit_code == 3
        assert body["status"] == "not_found"
    assert not (tmp_path / "none").exists()


def test_factory_refuses_remote(tmp_path):
    outcome, _ = run(tmp_path, "--remote", "https://example.org", "factory", "status")
    assert outcome.exit_code == 1


def test_hosted_factory_serves_template_and_refuses_files(service):
    overview = service.lookup(Request(operation="factory"))
    assert overview.status == "ok" and "roles:" in overview.data["template"]
    for section in ("init", "up", "status", "logs"):
        result = service.lookup(Request(operation="factory", section=section))
        assert result.status == "unavailable"


@pytest.mark.parametrize(
    ("confidence", "threshold", "stakes", "mode"),
    [
        (0.8, None, None, "system1"),
        (0.79, None, None, "system2"),
        (0.95, None, "high", "system2"),
        (0.6, 0.5, None, "system1"),
        (0.0, None, None, "system2"),
        (1.0, None, "low", "system1"),
    ],
)
def test_route_is_deterministic(confidence, threshold, stakes, mode):
    assert route(confidence, threshold, stakes)["decision"]["mode"] == mode
    assert route(confidence, threshold, stakes) == route(confidence, threshold, stakes)


def test_decision_commands(tmp_path):
    outcome, body = run(tmp_path, "decision", "system1")
    assert outcome.exit_code == 0 and body["answer"].startswith("System 1: fast, intuitive")
    outcome, body = run(tmp_path, "decision", "system2")
    assert body["data"]["mode"]["steps"] == ["plan", "verify", "commit"]
    outcome, body = run(tmp_path, "decision", "route")
    assert body["data"]["decision"] is None
    assert "confidence >= 0.8 -> system1" in body["data"]["rules"]
    outcome, body = run(tmp_path, "decision", "route", "--confidence", "0.65")
    assert body["data"]["decision"]["mode"] == "system2"
    outcome, _ = run(tmp_path, "decision", "route", "--confidence", "1.5")
    assert outcome.exit_code == 2


def test_decision_request_validation():
    with pytest.raises(ValueError):
        Request(operation="decision", section="system1", confidence=0.5)
    with pytest.raises(ValueError):
        Request(operation="learn", stakes="high")
    assert Request(operation="decision", section="route", confidence=0.5).confidence == 0.5


def test_capabilities_list_factory_and_decision(tmp_path):
    _, body = run(tmp_path, "capabilities")
    names = {c["name"] for c in body["commands"]}
    assert {"factory", "decision"} <= names


def test_a2a_card_lists_decision_skill(service):
    pytest.importorskip("a2a")
    from agenteng.a2a import agent_card

    skills = {s.id for s in agent_card(service).skills}
    assert "agenteng-decision" in skills
