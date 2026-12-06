"""Frontier Engineering curated override, tools path, ask routing and copy guards."""

from __future__ import annotations

import json
import re
from pathlib import Path

from agenteng.catalogue import load_catalogue
from agenteng.models import Request
from agenteng.output import make_console
from agenteng.render import render_result
from agenteng.service import Service

ROOT = Path(__file__).resolve().parents[1]
CURATED = ROOT / "scripts" / "curated" / "frontier-engineering.json"
ORIGIN_HREF = "https://www.youtube.com/watch?v=4AiKCcx825g"
ORIGIN_LABEL = (
    "Introduced at AWS re:Invent 2026 by Martin Beeby, Principal Developer Advocate at AWS"
)
DESCRIPTION = (
    "Designing the systems, environments, workflows and feedback loops that let AI agents "
    "build, test, ship and maintain software, while humans stay responsible for the outcomes. "
    "Developers act as architects who define intent, requirements, boundaries and acceptance criteria."
)
PRINCIPLES = (
    "Architect, not typist. A codebase built for agents. Fast feedback loops. "
    "Trust boundaries, not agents. Continuously tune the agent setup."
)


def lookup(**kw):
    return Service().lookup(Request(**kw))


PRODUCTIVITY_CLAIM = re.compile(
    r"""
    (?:
        \b\d+(?:\.\d+)?\s*x\b
        | \b\d+(?:\.\d+)?\s*%
        | \b(?:hours?|days?|weeks?|months?)\s+(?:saved|faster|less|more)
        | \b(?:saved|saves|faster by|increased|increase(?:d|s)?)\s+\d
        | \bproductivit
        | \bspeed(?:ing)?\s+up\s+by
    )
    """,
    re.I | re.X,
)


def _frontier_texts() -> list[str]:
    curated = json.loads(CURATED.read_text())
    live = next(d for d in load_catalogue().disciplines if d.id == "frontier")
    return [
        json.dumps(curated, ensure_ascii=False),
        curated["description"],
        curated["principles"],
        curated["origin"]["label"],
        live.description,
        live.principles or "",
        live.origin.label if live.origin else "",
    ]


def test_curated_override_matches_catalogue_and_is_hashed_into_docs():
    curated = json.loads(CURATED.read_text())
    assert curated["id"] == "frontier"
    assert curated["title"] == "Frontier Engineering"
    assert curated["short"] == "Frontier"
    assert curated["description"] == DESCRIPTION
    assert curated["principles"] == PRINCIPLES
    assert curated["origin"] == {"label": ORIGIN_LABEL, "href": ORIGIN_HREF}
    assert "retire" in curated["_note"].casefold()

    live = next(d for d in load_catalogue().disciplines if d.id == "frontier")
    assert live.title == "Frontier Engineering"
    assert live.description == DESCRIPTION
    assert live.principles == PRINCIPLES
    assert live.origin is not None
    assert live.origin.label == ORIGIN_LABEL
    assert str(live.origin.href) == ORIGIN_HREF

    ids = [d.id for d in load_catalogue().disciplines]
    assert ids[-5:] == ["factory", "frontier", "goal", "decision", "verification"]
    assert "goal" in ids
    exporter = (ROOT / "scripts" / "export-website.mjs").read_text()
    assert "scripts/curated/frontier-engineering.json" in exporter
    assert "The override is redundant; confirm and retire it." in exporter
    sync = (ROOT / "docs" / "SITE-SYNC.md").read_text()
    assert "Frontier Engineering curated override" in sync


def test_frontier_entry_has_no_em_dashes_superqode_or_productivity_claims():
    for text in _frontier_texts():
        assert "\N{EM DASH}" not in text
        assert "superqode" not in text.casefold()
        assert not PRODUCTIVITY_CLAIM.search(text), text


def test_disciplines_lists_frontier_with_origin_and_principles():
    result = lookup(operation="disciplines")
    items = result.data["items"]
    assert len(items) == 17
    row = next(d for d in items if d["id"] == "frontier")
    assert row["name"] == "Frontier Engineering"
    assert row["description"] == DESCRIPTION
    assert row["principles"] == PRINCIPLES
    assert row["origin"] == {"label": ORIGIN_LABEL, "href": ORIGIN_HREF}
    assert row["in_directory"] is False
    assert row["note"] == "no tool listings yet"
    assert row["tool_count"] is None
    assert ORIGIN_LABEL in result.answer
    assert ORIGIN_HREF in result.answer
    assert "Frontier Engineering principles:" in result.answer
    assert "\N{EM DASH}" not in result.answer
    assert "SuperQode" not in result.answer
    console = make_console(record=True, width=400)
    render_result(result, "disciplines", console)
    text = console.export_text()
    assert "frontier" in text
    assert "Frontier Engineering" in text
    assert PRINCIPLES in text
    assert ORIGIN_HREF in text


def test_tools_discipline_frontier_is_empty_ok():
    result = lookup(operation="tools", discipline="frontier")
    assert result.status == "ok"
    assert result.data["total"] == 0
    assert result.data["items"] == []
    assert "no tool listings yet" in result.answer.casefold() or result.answer.startswith(
        "0 directory"
    )
    assert "agenteng learn frontier" in result.answer


def test_ask_routes_frontier_and_frontier_engineering():
    for query in (
        "what is frontier engineering",
        "What is Frontier Engineering?",
        "explain frontier",
        "define frontier engineering",
        "tell me about frontier engineering",
    ):
        result = lookup(operation="ask", query=query)
        assert result.status == "ok", query
        assert result.data["id"] == "frontier", (query, result.data)
        assert result.data["description"] == DESCRIPTION
        assert result.data["principles"] == PRINCIPLES
        assert result.data["origin"]["href"] == ORIGIN_HREF
        assert "no tool listings yet" in result.answer.casefold()
        assert DESCRIPTION in result.answer
        assert PRINCIPLES in result.answer
        assert ORIGIN_LABEL in result.answer
        assert ORIGIN_HREF in result.answer
        assert "\N{EM DASH}" not in result.answer
        assert "SuperQode" not in result.answer
        assert not PRODUCTIVITY_CLAIM.search(result.answer)


def test_ask_frontier_tools_still_uses_tools_path():
    result = lookup(operation="ask", query="tools for frontier engineering")
    assert result.status == "ok"
    assert result.data.get("total") == 0
    assert "agenteng learn frontier" in result.answer


def test_learn_frontier_includes_origin_and_principles():
    result = lookup(operation="learn", discipline="frontier")
    assert result.status == "ok"
    assert result.data["discipline"]["id"] == "frontier"
    assert result.data["discipline"]["principles"] == PRINCIPLES
    assert result.data["discipline"]["origin"]["href"] == ORIGIN_HREF
    assert result.data["tool_count"] == 0
