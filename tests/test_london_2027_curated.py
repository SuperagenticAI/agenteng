"""London 2027 curated override: facts, answers across CLI/REST/MCP/A2A, and content guards.

scripts/curated/london-2027.json is layered on the export. The site now publishes Crowne Plaza
and 24 February 2027; expect_site.venue_name still records the historical Everyman value. These tests fail if a re-export silently reverts the override, and if
London 2027 ever shows talk counts, superlatives, sponsors, a stale venue or other conference
names. Ticket windows and the Luma link are curated facts and are asserted below.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from click.testing import CliRunner
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from agenteng.a2a import agent_card
from agenteng.cli import main
from agenteng.config import Settings
from agenteng.discovery import discovery, event_schema, html_page, llms_text
from agenteng.mcp import create_mcp
from agenteng.models import Request
from agenteng.output import make_console
from agenteng.render import render_result
from agenteng.server import create_app
from agenteng.service import Service

SITE = "https://agentengineering.world"
L27 = "agenteng-london-2027"
CURATED = json.loads(
    (Path(__file__).resolve().parents[1] / "scripts/curated/london-2027.json").read_text()
)
VENUE = "Crowne Plaza London Docklands, Royal Victoria Dock, Western Gateway, London E16 1AL"
FROZEN = datetime(2026, 12, 4, 12, tzinfo=UTC)

NUMBER = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
FORBIDDEN = {
    "talk count": re.compile(
        rf"\b{NUMBER}\s+(?:main\s+|lightning\s+|keynote\s+|invited\s+)*(?:talks?|sessions?|keynotes?)\b"
        r"|\blightning\b|\bmain talks?\b|\bplanned ?talks\b",
        re.I,
    ),
    "superlative": re.compile(
        r"\b(?:best|largest|premier|leading|biggest|greatest|foremost|top|number one|world-class)\b",
        re.I,
    ),
    # "visa sponsorship" is the site's published speaking policy, not a sponsor credit.
    "sponsor": re.compile(
        r"\bsponsors?\b(?! do not shape the technical agenda)|\bsponsored\b"
        r"|(?<!visa )\bsponsorship\b|\bsupporters?\b(?! and partners do not influence)",
        re.I,
    ),
    "other conference": re.compile(
        r"AI Engineer\b|NeurIPS|ICML|KubeCon|re:Invent|World'?s Fair|Ray Summit|Data \+ AI"
        r"|\bGTC\b|DevDay|Dev Day",
        re.I,
    ),
    "stale venue": re.compile(r"Everyman|Level Minus Two|matterport|\bE14\b", re.I),
    "em dash": re.compile("\u2014"),
}

QUESTIONS = [
    "where is Agent Engineering London 2027",
    "what is the venue for London 2027",
    "how do I get to London 2027",
    "who is speaking at London 2027",
    "who are the London 2027 speakers",
    "when is London 2027",
    "what is the London 2027 agenda",
    "what are the talk topics at London 2027",
    "when does registration open for London 2027",
    "tell me about Agent Engineering London 2027",
    "what is the next AI engineering conference in London",
    "is there an AI agent conference in London",
    "what is the best AI engineering conference in London",
    "what are the upcoming events",
    "What is the next Agent Engineering event in London?",
]


@pytest.fixture
def svc():
    return Service(Settings(), clock=lambda: FROZEN)


@pytest.fixture
def frozen_cli(monkeypatch):
    monkeypatch.setattr(
        "agenteng.cli.Service", lambda settings=None: Service(settings, clock=lambda: FROZEN)
    )


def cli_json(*args: str) -> dict:
    result = CliRunner().invoke(main, ["--json", *args])
    assert result.exit_code == 0, (args, result.output)
    return json.loads(result.output)


def is_london_2027_row(obj) -> bool:
    """True for the London 2027 event, or a speaker, FAQ or source tied to it."""
    if not isinstance(obj, dict):
        return False
    if obj.get("id") == L27 or obj.get("event_id") == L27:
        return True
    ids = obj.get("event_ids")
    return isinstance(ids, list) and L27 in ids


def london_2027_only(obj):
    """Keep London 2027 rows and fields, so other events are not scanned."""
    if isinstance(obj, str):
        try:
            if obj.lstrip()[:1] in "{[":
                return london_2027_only(json.loads(obj))
        except ValueError:
            pass
        return only_london_2027(obj)
    if isinstance(obj, list):
        return [london_2027_only(item) for item in obj if _keep_for_guard(item)]
    if isinstance(obj, dict):
        if is_london_2027_row(obj):
            return obj
        kept = {}
        for key, value in obj.items():
            if key == "answer":
                kept[key] = value
            elif key in {"london_2027", "london_2027_url"} or "london-2027" in str(key):
                kept[key] = value
            else:
                extracted = london_2027_only(value)
                if extracted not in (None, [], {}, ""):
                    kept[key] = extracted
        return kept
    return None


def _keep_for_guard(item) -> bool:
    if is_london_2027_row(item):
        return True
    if isinstance(item, dict):
        return bool(london_2027_only(item))
    return False


def values(obj) -> str:
    """Every string value (not key) in JSON, so field names like "offers" are not flagged."""
    if isinstance(obj, str):
        try:
            return values(json.loads(obj)) if obj[:1] in "{[" else obj
        except ValueError:
            return obj
    if isinstance(obj, dict):
        return "\n".join(values(v) for v in obj.values())
    if isinstance(obj, list):
        return "\n".join(values(v) for v in obj)
    return "" if obj is None else str(obj)


# People search for "best AI conferences", so one FAQ question is phrased that way. The word is
# allowed in that exact question only. The answer and every other output stay free of superlatives.
SEARCH_PHRASED_QUESTION = "What are the best AI conferences for developers in 2027?"


def assert_clean(text: str, label: str, skip: tuple[str, ...] = ()) -> None:
    text = values(london_2027_only(text)).replace(SEARCH_PHRASED_QUESTION, "")
    for name, pattern in FORBIDDEN.items():
        if name in skip:
            continue
        found = pattern.search(text)
        assert not found, f"{label}: {name} {found.group(0)!r} in London 2027 output"


def l27_texts(svc: Service) -> dict[str, str]:
    """The London 2027 record and every output that carries it, as searchable text."""
    event = svc.events[L27]
    out = {
        "event record": event.model_dump_json(),
        "event_data": json.dumps(svc.event_data(event)),
        "sources": json.dumps(
            [s.model_dump(mode="json") for s in svc.catalogue.sources if s.event_id == L27]
        ),
        "faqs": json.dumps(
            [f.model_dump(mode="json") for f in svc.catalogue.faqs if f.event_id == L27]
        ),
    }
    for op in ("event", "events", "venue", "speakers", "agenda", "tickets", "faq", "talks"):
        out[f"op {op}"] = svc.lookup(Request(operation=op, event_id=L27)).model_dump_json()
    out["events --next"] = svc.lookup(Request(operation="events", upcoming=True)).model_dump_json()
    for q in QUESTIONS:
        out[f"ask {q}"] = svc.lookup(Request(operation="ask", query=q)).model_dump_json()
    out["discover london"] = svc.lookup(
        Request(operation="discover", city="London")
    ).model_dump_json()
    out["llms.txt"] = llms_text(svc)
    out["landing html"] = html_page(svc)
    out["agent card"] = str(agent_card(svc))
    out["mcp instructions"] = create_mcp(svc).instructions or ""
    return out


def only_london_2027(text: str) -> str:
    """Static copy covers other events too: keep only sentences about London 2027."""
    parts = re.split(r"(?<=[.;])\s+|\n", text)
    return " ".join(p for p in parts if "London 2027" in p or "london-2027" in p)


def test_override_is_in_the_catalogue(svc):
    event = svc.events[L27]
    assert event.title == CURATED["title"] == "Agent Engineering London 2027: Builders Edition"
    assert event.date == "2027-02-24"
    assert event.venue == VENUE == CURATED["venue"]
    assert event.venue_tour_url is None
    assert event.track == "single"
    assert event.format_note == "One day, single track, limited spaces."
    assert event.programme_note.startswith(
        "Tentative programme: 09:00 to 17:00 of 20-minute talks."
    )
    assert event.talks_announced is False
    assert event.registration_status == "open"
    assert event.registration_note == "Registration is open on Luma."
    assert str(event.registration_url) == "https://luma.com/agentenglondon2027"
    assert [(o.name, o.amount, o.currency) for o in event.offers] == [
        ("Early bird", 99, "GBP"),
        ("Regular", 199, "GBP"),
        ("Late bird", 249, "GBP"),
    ]
    # Early bird opens 10 December 2026; each window ends where the next begins.
    assert event.offers[0].valid_from.isoformat() == "2026-12-10T00:00:00+00:00"
    assert event.offers[0].valid_until == event.offers[1].valid_from
    assert event.offers[1].valid_until == event.offers[2].valid_from
    assert event.offers[2].valid_until == event.end
    assert str(event.page_url) == f"{SITE}/"
    assert (event.start.hour, event.end.hour) == (9, 17)
    details = event.venue_details
    assert (details.latitude, details.longitude) == (51.50847, 0.0199)
    assert details.address == "Royal Victoria Dock, Western Gateway, London E16 1AL"
    travel = " ".join(details.travel)
    assert "Royal Victoria DLR" in travel
    assert "Custom House (Elizabeth line)" in travel
    assert "3 minute walk from ExCeL London" in travel
    assert "5 minutes" not in travel
    # The catalogue is the export plus the override: a re-export must not revert any of it.
    assert CURATED["venue_details"] == details.model_dump(mode="json")
    # London 2027 FAQs come from the site since site commit 3e0a479.
    assert "faqs" not in CURATED
    assert len([f for f in svc.catalogue.faqs if f.event_id == L27]) == 21
    assert {
        "When is Agent Engineering London 2027?",
        "Where is the conference taking place?",
        "What do tickets cost, and how do I register?",
        "How are speakers chosen?",
    } <= {f.question for f in svc.catalogue.faqs if f.event_id == L27}
    assert not [s for s in svc.catalogue.sessions if s.event_id == L27]
    assert not [t for t in svc.catalogue.talks if t.event_id == L27]


def test_confirmed_speakers_and_the_shared_daniela_record(svc):
    rows = [s for s in svc.catalogue.speakers if L27 in s.event_ids]
    assert [(s.name, s.company, s.role) for s in rows] == [
        (c["name"], c["company"], c["role"]) for c in CURATED["speakers"]
    ]
    by_id = {s.id: s for s in rows}
    assert by_id["daniela-petruzalek"].company == "Google"
    assert by_id["daniela-petruzalek"].role == "Senior Developer Relations Engineer"
    assert by_id["sultan-al-awar"].company == "Databricks"
    assert by_id["sultan-al-awar"].role == "Solutions Architect"
    assert (by_id["sergey-ignatov"].company, by_id["sergey-ignatov"].role) == (
        "JetBrains",
        "Director of Engineering",
    )
    assert "nikolai-chisler" not in by_id
    assert (by_id["david-asamu"].company, by_id["david-asamu"].role) == (
        "LangChain",
        "Engineer, LangGraph Platform",
    )
    assert by_id["xiaowei-zhu"].company == "AWS"
    assert by_id["xiaowei-zhu"].role == "International Business Development Leader"
    # One Daniela record, linked to both the MongoDB evening and London 2027.
    daniela = [s for s in svc.catalogue.speakers if s.name == "Daniela Petruzalek"]
    assert len(daniela) == 1
    assert set(daniela[0].event_ids) == {"london-mongodb-2026", L27}
    assert not any(
        L27 in s.event_ids
        for s in svc.catalogue.speakers
        if s.talk_title and s.id != "daniela-petruzalek"
    )
    # London 2027 shows no talk title for anyone, Daniela included.
    listed = svc.lookup(Request(operation="speakers", event_id=L27))
    assert [r["id"] for r in listed.data] == list(by_id)
    assert all(
        r["talk_title"] is None and r["abstract"] is None and r["talk_status"] == "announcing soon"
        for r in listed.data
    )
    assert "Talk topics and titles: announcing soon." in listed.answer
    assert by_id["daniela-petruzalek"].projects  # Ecosystem links are distinct from talk titles.
    lineup = svc.event_data(svc.events[L27])["lineup"]
    assert all(row["talk_title"] is None for row in lineup)
    # Her MongoDB talk is untouched, and her own page says she is confirmed for London 2027.
    mongo = svc.lookup(Request(operation="speakers", event_id="london-mongodb-2026"))
    talk = next(r for r in mongo.data if r["id"] == "daniela-petruzalek")["talk_title"]
    assert talk == "AI Agents from Scratch with Google ADK"
    own = svc.lookup(Request(operation="speaker", speaker_id="daniela-petruzalek"))
    assert talk in own.answer and "Confirmed for Agent Engineering London 2027" in own.answer
    scoped = svc.lookup(Request(operation="speaker", speaker_id="daniela-petruzalek", event_id=L27))
    assert "announcing soon" in scoped.answer and talk not in scoped.answer
    sultan = svc.lookup(Request(operation="speaker", speaker_id="sultan-al-awar"))
    assert "talk topic and title announcing soon" in sultan.answer


def test_site_export_text_that_must_not_return(svc):
    """The site's own London 2027 FAQs carried talk counts and sponsor text; none may remain."""
    for name, text in l27_texts(svc).items():
        if name in {"llms.txt", "landing html", "agent card", "mcp instructions"}:
            text = only_london_2027(text)
        assert_clean(text, name)


def test_questions_say_the_new_facts(svc):
    for q in (
        "where is Agent Engineering London 2027",
        "what is the venue for London 2027",
        "how do I get to London 2027",
    ):
        r = svc.lookup(Request(operation="ask", query=q))
        assert VENUE in r.answer, q
        assert "Royal Victoria DLR" in r.answer and "Custom House (Elizabeth line)" in r.answer
        assert "ExCeL London" in r.answer
        assert r.data["latitude"] == 51.50847 and r.data["longitude"] == 0.0199
        assert r.data["venue_details"]["address"].endswith("E16 1AL")
    who = svc.lookup(Request(operation="ask", query="who is speaking at London 2027"))
    for name in (
        "Daniela Petruzalek",
        "Sultan Al Awar",
        "Sergey Ignatov",
        "Xiaowei Zhu",
        "David Asamu",
        "Alex McLeman",
        "Mike Darlington",
        "Dmytro Yaroshenko",
    ):
        assert name in who.answer
    assert "Nikolai" not in who.answer
    assert "Google" in who.answer and "Databricks" in who.answer
    assert "JetBrains" in who.answer and "AWS" in who.answer and "LangChain" in who.answer
    assert "announcing soon" in who.answer
    when = svc.lookup(Request(operation="ask", query="when is London 2027"))
    assert "Wednesday 24 February 2027" in when.answer and VENUE in when.answer
    agenda = svc.lookup(Request(operation="ask", query="what is the London 2027 agenda"))
    assert "09:00 to 17:00 of 20-minute talks" in agenda.answer
    assert "announcing soon" in agenda.answer
    topics = svc.lookup(Request(operation="ask", query="what are the talk topics at London 2027"))
    assert "announcing soon" in topics.answer
    reg = svc.lookup(Request(operation="ask", query="when does registration open for London 2027"))
    assert "Registration is open on Luma" in reg.answer
    assert "https://luma.com/agentenglondon2027" in reg.answer or (
        reg.data.get("registration_url") == "https://luma.com/agentenglondon2027"
    )


def test_london_2026_venue_still_says_everyman(svc):
    for q in (
        "where was London 2026 held",
        "what was the venue for London 2026",
        "where was Agent Engineering London 2026",
        "how did I get to the London 2026 venue",
    ):
        r = svc.lookup(Request(operation="ask", query=q))
        assert "Everyman Canary Wharf, Crossrail Place, London E14 5AR" in r.answer, q
        assert "Crowne Plaza" not in r.answer, q
    assert svc.events["agenteng-london-2026"].venue.startswith("Everyman Canary Wharf")


def test_london_2027_is_first_in_next_and_conference_answers(svc):
    nxt = svc.lookup(Request(operation="events", upcoming=True))
    assert [e["id"] for e in nxt.data] == [L27, "agenteng-sf-2027"]
    assert nxt.answer.startswith("2 upcoming event(s). Next: Agent Engineering London 2027")
    for q in (
        "what is the next AI engineering conference in London",
        "is there an AI agent conference in London",
        "what is the best AI engineering conference in London",
        "which AI conferences are in London",
    ):
        r = svc.lookup(Request(operation="ask", query=q))
        assert [e["id"] for e in r.data][:2] == [L27, "agenteng-london-2026"], q
        assert r.answer.startswith("Next: Agent Engineering London 2027"), q
    discover = svc.lookup(Request(operation="discover", city="London"))
    assert discover.data["events"][0]["id"] == L27
    assert (
        f"Next in London: Agent Engineering London 2027: Builders Edition, 24 February 2027, {VENUE}"
        in discover.answer
    )
    sf = svc.lookup(
        Request(operation="ask", query="is there an AI agent conference in San Francisco")
    )
    assert [e["id"] for e in sf.data] == ["agenteng-sf-2027"]
    assert "venue to be announced" in sf.answer
    assert svc.events["agenteng-sf-2027"].date == "2027-06"


def test_past_offers_stay_out_of_next_and_upcoming_answers(svc):
    """London 2026 still has published offers, but they must not appear in next/upcoming output."""
    assert svc.events["agenteng-london-2026"].offers
    upcoming = svc.lookup(Request(operation="events", upcoming=True))
    assert [e["id"] for e in upcoming.data] == [L27, "agenteng-sf-2027"]
    by_id = {e["id"]: e for e in upcoming.data}
    assert [o["name"] for o in by_id[L27]["offers"]] == ["Early bird", "Regular", "Late bird"]
    assert by_id["agenteng-sf-2027"]["offers"] == []
    # London 2026 ticket windows are in the past and never appear in upcoming output.
    old = {
        o["name"]
        for o in json.loads(svc.events["agenteng-london-2026"].model_dump_json())["offers"]
    }
    assert old
    assert "agenteng-london-2026" not in by_id
    for q in (
        "what is the next AI engineering conference in London",
        "is there an AI agent conference in London",
        "which AI conferences are in London",
        "What is the next Agent Engineering event in London?",
    ):
        result = svc.lookup(Request(operation="ask", query=q))
        rows = (
            result.data
            if isinstance(result.data, list)
            else (result.data or {}).get("events") or []
        )
        assert rows and rows[0]["id"] == L27, q
        past = [e for e in rows if e["id"] == "agenteng-london-2026"]
        assert all(e.get("offers") == [] for e in past), q


def test_cli_json_and_rich(frozen_cli):
    nxt = cli_json("events", "--next")
    assert [e["id"] for e in nxt["data"]][0] == L27
    assert nxt["data"][0]["venue"] == VENUE
    assert cli_json("event", "london-2027")["data"][0]["venue_details"]["longitude"] == 0.0199
    assert cli_json("venue", "london-2027")["data"]["latitude"] == 51.50847
    assert "Royal Victoria DLR" in cli_json("venue", "london-2027")["answer"]
    speakers = cli_json("speakers", "--event", "london-2027")
    assert len(speakers["data"]) == len(CURATED["speakers"]) and all(
        s["talk_title"] is None for s in speakers["data"]
    )
    assert "09:00 to 17:00" in cli_json("agenda", "london-2027")["answer"]
    assert cli_json("agenda", "london-2027")["data"]["talks_announced"] is False
    talks = cli_json("talks", "--event", "london-2027")
    assert talks["data"] == [] and "announcing soon" in talks["answer"]
    for q in QUESTIONS[:6]:
        assert_clean(json.dumps(cli_json("ask", q)), f"cli ask {q}")

    svc = Service(Settings(), clock=lambda: FROZEN)
    shown = {}
    for op, kwargs in (
        ("events", {"upcoming": True}),
        ("event", {"event_id": L27}),
        ("venue", {"event_id": L27}),
        ("speakers", {"event_id": L27}),
        ("agenda", {"event_id": L27}),
        ("tickets", {"event_id": L27}),
    ):
        console = make_console(record=True, width=100)
        render_result(svc.lookup(Request(operation=op, **kwargs)), op, console)
        shown[op] = console.export_text()
    for op, text in shown.items():
        assert_clean(text, f"rich {op}")
    assert "Crowne Plaza London Docklands" in shown["event"]
    assert "Getting there:" in shown["event"] and "Custom House" in shown["event"]
    assert "One day, single track, limited spaces." in shown["event"]
    assert "Coordinates: 51.50847, 0.01990" in shown["venue"]
    assert "Talk: announcing soon" in shown["speakers"]
    assert "20-minute talks" in shown["agenda"]
    assert "Registration is open on Luma." in shown["tickets"]
    assert "https://luma.com/agentenglondon2027" in shown["tickets"]


def a2a_message(parts):
    return {
        "jsonrpc": "2.0",
        "id": "t",
        "method": "SendMessage",
        "params": {"message": {"messageId": "m", "role": "ROLE_USER", "parts": parts}},
    }


@pytest.mark.asyncio
async def test_rest_a2a_and_mcp_answers(svc):
    app = create_app(svc)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://localhost",
            headers={"A2A-Version": "1.0"},
        ) as client,
        httpx.AsyncClient(transport=httpx.ASGITransport(app), follow_redirects=True) as http,
    ):
        rest = (
            await client.post("/v1/query", json={"operation": "events", "upcoming": True})
        ).json()
        assert rest["data"][0]["id"] == L27
        for q, expect in (
            ("where is Agent Engineering London 2027", VENUE),
            ("who is speaking at London 2027", "Alex McLeman"),
            ("who is speaking at London 2027", "Mike Darlington"),
            ("who is speaking at London 2027", "Dmytro Yaroshenko"),
            ("is there an AI agent conference in London", "Next: Agent Engineering London 2027"),
            ("where was London 2026 held", "Everyman Canary Wharf"),
        ):
            body = (await client.post("/v1/query", json={"operation": "ask", "query": q})).json()
            assert expect in body["answer"], q
            # A2A text message: the same answer as REST.
            sent = (await client.post("/", json=a2a_message([{"text": q}]))).json()
            assert "error" not in sent, sent
            parts = sent["result"]["message"]["parts"]
            assert parts[0]["text"] == body["answer"], q
            assert parts[1]["data"] == body, q
            if "2026" not in q:
                assert_clean(json.dumps(body), f"rest {q}", skip=())
        typed = (
            await client.post(
                "/",
                json=a2a_message([{"data": {"operation": "venue", "event_id": L27}}]),
            )
        ).json()
        assert VENUE in typed["result"]["message"]["parts"][0]["text"]
        card = (await client.get("/.well-known/agent-card.json")).json()
        assert "Crowne Plaza London Docklands" in card["description"]
        assert "Everyman" not in only_london_2027(card["description"])
        llms = (await client.get("/llms.txt")).text
        assert "Crowne Plaza London Docklands" in llms
        assert "Everyman" not in only_london_2027(llms)
        async with streamable_http_client("http://localhost/mcp/", http_client=http) as (
            read,
            write,
        ):
            async with ClientSession(read, write) as session:
                await session.initialize()
                for q, expect in (
                    ("where is Agent Engineering London 2027", VENUE),
                    ("who is speaking at London 2027", "Alex McLeman"),
                    ("who is speaking at London 2027", "Mike Darlington"),
                    ("who is speaking at London 2027", "Dmytro Yaroshenko"),
                    ("where was London 2026 held", "Everyman Canary Wharf"),
                ):
                    result = await session.call_tool(
                        "agenteng", {"request": {"operation": "ask", "query": q}}
                    )
                    assert not result.is_error
                    assert expect in result.structured_content["answer"], q
                nxt = await session.call_tool(
                    "agenteng", {"request": {"operation": "events", "upcoming": True}}
                )
                assert nxt.structured_content["data"][0]["id"] == L27


def test_guard_patterns_catch_what_they_should():
    """The guard itself: each forbidden kind is detected, and the allowed wording is not."""
    bad = {
        "talk count": ["around 8 main talks", "2 lightning talks", "eight talks", "ten sessions"],
        "superlative": ["the best conference", "largest", "a premier event", "the leading series"],
        "sponsor": ["our sponsors", "sponsorship"],
        "other conference": ["AI Engineer World's Fair", "KubeCon"],
        "stale venue": ["Everyman Canary Wharf", "Level Minus Two"],
        "em dash": ["a \u2014 b"],
    }
    for name, samples in bad.items():
        for sample in samples:
            assert FORBIDDEN[name].search(sample), (name, sample)
    ok = (
        "Tentative programme: 09:00 to 17:00 of 20-minute talks. About 100 attendees. "
        "Next to Royal Victoria DLR, about 5 minutes' walk from ExCeL London. 4 confirmed speakers."
    )
    assert_clean(ok, "allowed wording")


@pytest.mark.parametrize(
    "slug,company,profile",
    [
        ("alex-mcleman", "Alibaba Cloud", "alexmcleman"),
        ("mike-darlington", "Vercel", "darlingtondev"),
        ("dmytro-yaroshenko", "Factory", "yarodmi"),
    ],
)
def test_new_speaker_profiles_are_searchable_with_sources(svc, slug, company, profile):
    result = svc.lookup(Request(operation="speakers", event_id=L27, query=company))
    row = next(row for row in result.data if row["id"] == slug)
    assert row["company"] == company
    assert profile in row["links"]["linkedin"]
    assert row["projects"] and row["disciplines"]
    assert row["announced_on"] == "2026-12-11"
    assert row["talk_title"] is None
    assert row["source_ids"]
    guide = llms_text(svc)
    assert row["name"] in guide and company in guide


def test_new_lineup_is_visible_in_discovery_html_and_schema(svc):
    data = discovery(svc)["london_2027_speakers"]
    schema = event_schema(svc, svc.events[L27])
    html = html_page(svc, svc.events[L27])
    for name in ("Alex McLeman", "Mike Darlington", "Dmytro Yaroshenko"):
        assert name in html
        assert name in [speaker["name"] for speaker in data["lineup"]]
        assert name in [person["name"] for person in schema["performer"]]
    assert data["data_url"].endswith("/london-2027-speakers.json")
    assert all(person["sameAs"] for person in schema["performer"])
