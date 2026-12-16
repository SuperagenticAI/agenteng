"""One catalogue service used unchanged by CLI, MCP and A2A."""

from __future__ import annotations

import asyncio
import hmac
import re
import threading
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from .calendar import calendar
from .catalogue import load_catalogue
from .config import Settings
from .models import Catalogue, Event, Request, Result, Session, Speaker
from .participation import CITIES
from .tool_directory import TOOL_OPERATIONS, ToolDirectory, load_tool_directory


LONDON_ID = "agenteng-london-2026"
EVENT_ALIASES = {
    "mongodb-london": "london-mongodb-2026",
    "london-2027": "agenteng-london-2027",
    "london-2026": "agenteng-london-2026",
    "sf-2027": "agenteng-sf-2027",
    "san-francisco-2027": "agenteng-sf-2027",
}
# Renamed gallery slugs; the site redirects the old /gallery/<slug> pages too.
OLD_GALLERY_SLUGS = {"sf-harness-engineering-2026-full-event": "sf-harness-engineering-2026-recap"}
# "Will talks be recorded?", "Are the talks recorded?": the published FAQ answer.
RECORDED_QUESTION = re.compile(
    r"^\s*(?:will|are|were|is|was|do|does|did|can)\b.*\b(?:recorded|recordings?|videos?)\b",
    re.I,
)


def terms(text: str) -> set[str]:
    stop = {
        "the",
        "and",
        "for",
        "with",
        "what",
        "when",
        "where",
        "which",
        "are",
        "can",
        "about",
        "how",
        "does",
        "this",
        "that",
        "please",
        "tell",
        "me",
        "is",
        "a",
        "of",
    }
    return {x for x in re.findall(r"[\w]+", text.casefold()) if x not in stop and len(x) > 1}


# Plain-English guide topics, first match wins. Checked after the registration desk
# and before tickets, so "Where is lunch?" never falls back to the events list.
PAST_FULLY_BOOKED = "The event was fully booked."


def long_date(iso: str) -> str:
    """2026-10-16 -> 16 October 2026. Month-only 2027-06 -> June 2027."""
    if len(iso) == 7:
        month = date.fromisoformat(iso + "-01")
        return f"{month.strftime('%B')} {month.year}"
    day = date.fromisoformat(iso)
    return f"{day.day} {day.strftime('%B')} {day.year}"


def weekday_date(iso: str) -> str:
    """2027-02-24 -> Wednesday 24 February 2027. Month-only 2027-06 -> June 2027."""
    if len(iso) == 7:
        return long_date(iso)
    return f"{date.fromisoformat(iso):%A} {long_date(iso)}"


def date_phrase(event: "Event") -> str:
    """'on Wednesday 24 February 2027' for day precision, 'in June 2027' for month precision."""
    if event.date_precision == "month":
        return f"in {long_date(event.date)}"
    return f"on {weekday_date(event.date)}"


def held_phrase(event: "Event") -> str:
    """'on 16 October 2026' for day precision, 'in July 2026' for month precision."""
    if event.date_precision == "month":
        return f"in {long_date(event.date)}"
    return f"on {long_date(event.date)}"


ANNOUNCING_SOON = "announcing soon"
VENUE_INTENT = re.compile(
    r"\b(?:where|venue|address|location|located|directions?|travel|transport|dlr|station|hotel"
    r"|map|held|hosted|postcode|coordinates|geo|nearest)\b|\bget(?:ting)? (?:to|there)\b",
    re.I,
)
DATE_INTENT = re.compile(r"\b(?:when|date|dates|day|weekday)\b", re.I)
SPEAKER_INTENT = re.compile(r"\b(?:who|speakers?|speaking|line-?up|presenters?|presenting)\b", re.I)
AGENDA_INTENT = re.compile(
    r"\b(?:agenda|schedule|programme|program|talks?|topics?|titles?|sessions?|timetable)\b",
    re.I,
)
REGISTRATION_INTENT = re.compile(
    r"\b(?:tickets?|register|registration|price|prices|cost|sign ?up|apply)\b", re.I
)
CONFERENCE_ID_PREFIX = "agenteng-"
A2A_TALKS_QUESTION = re.compile(r"\bagent[- ]to[- ]agent\b|\ba2a\b", re.I)
A2A_TALKS_WORDS = re.compile(r"\b(?:talks?|videos?|series|conversations?|clips?)\b", re.I)

GUIDE_TOPICS: tuple[tuple[str, str], ...] = (
    (
        "after",
        r"\bafter[- ]?(?:party|parties|event|the event|the conference|the talks|wards)\b"
        r"|\bwhat'?s on after\b|\bwhat is on after\b|\bafter\?|\bevening\b|\bpub\b",
    ),
    (
        "speaker-area",
        r"\bspeakers?'? ?(?:area|room|lounge)\b|\bgreen room\b"
        r"|\bwhere (?:do|should|can) (?:the )?speakers\b",
    ),
    (
        "help",
        r"\b(?:need|get|find|any) help\b|\bhelp on the day\b|\bstuck\b|\blost\b|\bemergency\b"
        r"|\bwho (?:do|can|should) i (?:contact|ask|talk to|message)\b"
        r"|\bcontact (?:someone|the organi[sz]ers?|for help|on the day)\b",
    ),
    ("social-area", r"\b(?:bar|social area|networking area|network)\b"),
    (
        "qna",
        r"\bq ?(?:&|and) ?a\b|\bqna\b|\bask (?:a|my|the|any) questions?\b"
        r"|\b(?:can|may) i ask\b|\bquestions? (?:for|to) (?:the )?speakers?\b",
    ),
    (
        "photography",
        r"\b(?:photos?|photograph\w*|pictures?|camera|film(?:ing)?|content creat\w*)\b",
    ),
    ("phones", r"\b(?:phones?|laptops?|mobile|silent|do (?:some )?work|work on)\b"),
    ("seating", r"\b(?:seats?|seating|sit|sitting)\b"),
    (
        "lunch",
        r"\b(?:lunch|food|eat|eating|pizzas?|dietary|diet|allerg\w*|vegan|vegetarian"
        r"|coffee|tea|drinks?|pastr\w*|breakfast|snacks?|refreshments?)\b",
    ),
)


class Service:
    def __init__(
        self,
        settings: Settings | None = None,
        catalogue: Catalogue | None = None,
        *,
        clock=None,
        provider=None,
        tool_directory: ToolDirectory | None = None,
    ):
        self.settings = settings or Settings.from_env()
        self.clock = clock or (lambda: datetime.now(UTC))
        self.provider = provider
        self.tool_directory = tool_directory or load_tool_directory()
        self._catalogue_etag: str | None = None
        self._apply_catalogue(catalogue or load_catalogue(self.settings.catalogue_path))
        # Optional inference is serialized per process; it is operator-only.
        self._model_slot = threading.Lock()
        self._chat_runtime = None

    def _apply_catalogue(self, catalogue: Catalogue) -> None:
        if any(event.city not in CITIES for event in catalogue.events):
            raise ValueError("AgentEng supports only London and San Francisco catalogues")
        sources = {s.id: s for s in catalogue.sources}
        events = {e.id: e for e in catalogue.events}
        # Ticket terms and old "buy on Luma / £ price" FAQ text are retired for fully
        # booked events: never cited and never offered as search excerpts.
        booked = {e.id for e in catalogue.events if e.registration_status == "fully_booked"}
        retired_sources = {
            s.id
            for s in catalogue.sources
            if s.event_id in booked
            and (
                s.kind == "tickets"
                or (
                    s.kind == "faq"
                    and re.search(r"£\s?\d|\bget your ticket\b", s.text, re.IGNORECASE)
                )
            )
        }
        self.catalogue = catalogue
        self.sources = sources
        self.events = events
        self.retired_sources = retired_sources

    def reload_catalogue(self, catalogue: Catalogue) -> bool:
        """Atomically swap in a newer validated catalogue. Returns True if source_hash changed."""
        if catalogue.source_hash == self.catalogue.source_hash:
            return False
        self._apply_catalogue(catalogue)
        return True

    async def refresh_catalogue_from_url(self, client=None) -> bool:
        """Fetch an updated catalogue JSON using ETag (If-None-Match) when configured."""
        url = self.settings.catalogue_url
        if not url:
            return False
        import httpx

        headers = {"Accept": "application/json"}
        if self._catalogue_etag:
            headers["If-None-Match"] = self._catalogue_etag
        owns_client = client is None
        http = client or httpx.AsyncClient(timeout=10.0, follow_redirects=True)
        try:
            response = await http.get(url, headers=headers)
            if response.status_code == 304:
                return False
            if response.status_code != 200 or len(response.content) > 5_000_000:
                return False
            updated = Catalogue.model_validate_json(response.content)
            etag = response.headers.get("etag")
            if etag:
                self._catalogue_etag = etag
            return self.reload_catalogue(updated)
        except Exception:
            return False
        finally:
            if owns_client:
                await http.aclose()

    def updates_result(self, request: Request) -> Result:
        """Chronological feed of recent speaker announcements, ticket windows, recordings and upcoming conferences."""
        now = self.clock()
        since_day = request.since[:10] if request.since else None
        city_filter = request.city.casefold() if request.city else None
        items: list[dict] = []
        source_ids: list[str] = []

        for event in self.catalogue.events:
            if request.event_id and event.id != request.event_id:
                continue
            if city_filter and event.city.casefold() != city_filter:
                continue
            st = self.state(event)
            if st in {"upcoming", "ongoing"}:
                published_day = self.catalogue.published_at.date().isoformat()
                if event.registration_status == "open" and event.registration_url:
                    active_offer = next(
                        (
                            o
                            for o in event.offers
                            if not o.sold_out
                            and o.valid_from <= now
                            and (o.valid_until is None or now < o.valid_until)
                        ),
                        None,
                    )
                    offer_note = (
                        f"{active_offer.name} {active_offer.currency} {active_offer.amount}"
                        + (
                            f" until {long_date(active_offer.valid_until.date().isoformat())}"
                            if active_offer.valid_until
                            else ""
                        )
                        if active_offer
                        else "Registration open"
                    )
                    items.append(
                        {
                            "kind": "registration",
                            "date": published_day,
                            "event_id": event.id,
                            "city": event.city,
                            "title": f"{event.title}: registration open",
                            "summary": f"{offer_note}. Venue: {event.venue}.",
                            "url": str(event.registration_url),
                            "page_url": str(event.page_url) if event.page_url else None,
                        }
                    )
                    source_ids.extend(event.source_ids)
                else:
                    items.append(
                        {
                            "kind": "upcoming_event",
                            "date": published_day,
                            "event_id": event.id,
                            "city": event.city,
                            "title": f"{event.title} ({event.date})",
                            "summary": event.tagline or f"{event.city} · {event.venue}",
                            "url": str(event.page_url) if event.page_url else None,
                        }
                    )
                    source_ids.extend(event.source_ids)

        for speaker in self.catalogue.speakers:
            if request.event_id and request.event_id not in speaker.event_ids:
                continue
            ev = next(
                (self.events[eid] for eid in speaker.event_ids if eid in self.events),
                None,
            )
            if ev is None:
                continue
            if city_filter and ev.city.casefold() != city_filter:
                continue
            ev_state = self.state(ev)
            if ev_state not in {"upcoming", "ongoing"} and not speaker.announced_on:
                continue
            ann_date = speaker.announced_on or self.catalogue.published_at.date().isoformat()
            if ev_state in {"upcoming", "ongoing"} or (since_day and ann_date >= since_day):
                role_part = f", {speaker.role}" if speaker.role else ""
                comp_part = f" ({speaker.company})" if speaker.company else ""
                items.append(
                    {
                        "kind": "speaker_announcement",
                        "date": ann_date,
                        "event_id": ev.id,
                        "city": ev.city,
                        "speaker_id": speaker.id,
                        "title": f"Speaker confirmed: {speaker.name}{comp_part}",
                        "summary": f"{speaker.name}{role_part}{comp_part} confirmed for {ev.title}.",
                        "url": (
                            f"{str(ev.page_url).rstrip('/')}/london-2027/speakers"
                            if ev.id == "agenteng-london-2027" and ev.page_url
                            else (str(ev.page_url) if ev.page_url else None)
                        ),
                    }
                )
                source_ids.extend(speaker.source_ids)

        for talk in self.catalogue.talks:
            if talk.ai_generated or not talk.youtube_id:
                continue
            if request.event_id and talk.event_id != request.event_id:
                continue
            if city_filter and talk.city.casefold() != city_filter:
                continue
            items.append(
                {
                    "kind": "recording",
                    "date": talk.date,
                    "event_id": talk.event_id,
                    "city": talk.city,
                    "slug": talk.slug,
                    "title": f"Recording published: {talk.title}",
                    "summary": talk.summary or f"{talk.event_name} ({talk.date})",
                    "url": f"https://www.youtube.com/watch?v={talk.youtube_id}",
                    "talk_url": str(talk.url),
                }
            )
            source_ids.extend(talk.source_ids)

        if since_day:
            items = [i for i in items if i["date"] >= since_day]

        priority = {
            "registration": 0,
            "speaker_announcement": 1,
            "upcoming_event": 2,
            "recording": 3,
        }
        items.sort(key=lambda i: (i["date"], -priority.get(i["kind"], 9), i["title"]), reverse=True)
        sliced = items[: request.limit]
        answer = (
            f"{len(sliced)} recent AgentEng update(s)"
            + (f" since {since_day}" if since_day else "")
            + f" (catalogue {self.catalogue.version}, published {self.catalogue.published_at.date().isoformat()})."
            if sliced
            else (
                f"No published AgentEng updates found since {since_day}."
                if since_day
                else "No published AgentEng updates available."
            )
        )
        return self.result(
            answer,
            {
                "count": len(sliced),
                "total": len(items),
                "since": since_day,
                "catalogue_version": self.catalogue.version,
                "published_at": self.catalogue.published_at.isoformat(),
                "updates": sliced,
            },
            source_ids,
        )

    def authorized(self, token: str | None) -> bool:
        expected = self.settings.operator_token
        return bool(expected and token and hmac.compare_digest(expected.encode(), token.encode()))

    def a2a_talks_result(self, tag: str = "") -> Result:
        """AI-generated Agent-to-Agent videos. Kept apart from speakers, talks and sessions."""
        page = self.catalogue.a2a_talks
        if page is None:
            return self.result(
                "No Agent-to-Agent (A2A) Talks are published in this catalogue.",
                [],
                status="not_found",
            )
        wanted = re.sub(r"[^a-z0-9]+", "-", tag.lower()).strip("-")
        videos = [v for v in page.videos if not wanted or wanted in {v.tag, v.id, v.session}]
        data = {
            "title": page.title,
            "url": str(page.url),
            "intro": page.intro,
            "disclaimer": page.disclaimer,
            "ai_generated": True,
            "part_of_programme": False,
            "videos": [v.model_dump(mode="json") for v in videos],
        }
        return self.result(
            f"{len(videos)} Agent-to-Agent (A2A) Talk video(s). {page.disclaimer}",
            data,
            page.source_ids,
            status="ok" if videos else "not_found",
        )

    def result(self, answer: str, data=None, source_ids=(), **kwargs) -> Result:
        now = self.clock()
        return Result(
            answer=answer,
            data={} if data is None else data,
            sources=[
                self.sources[s] for s in dict.fromkeys(source_ids) if s not in self.retired_sources
            ],
            catalogue_version=self.catalogue.version,
            evaluated_at=now,
            published_at=self.catalogue.published_at,
            stale=(now - self.catalogue.published_at).total_seconds()
            > self.settings.max_age_hours * 3600,
            **kwargs,
        )

    def state(self, event: Event) -> str:
        if event.cancelled:
            return "cancelled"
        local = self.clock().astimezone(ZoneInfo(event.timezone))
        if event.date_precision == "month":
            # Do not label an event past/upcoming within its unknown event month.
            month = local.strftime("%Y-%m")
            return "past" if event.date < month else "upcoming" if event.date > month else "unknown"
        if event.end:
            return (
                "past"
                if local >= event.end
                else "ongoing"
                if event.start and local >= event.start
                else "upcoming"
            )
        if event.start and local < event.start:
            return "upcoming"
        return (
            "past"
            if event.date < local.date().isoformat()
            else "unknown"
            if event.date == local.date().isoformat()
            else "upcoming"
        )

    def event_data(self, event):
        data = {**event.model_dump(mode="json"), "state": self.state(event)}
        if data["state"] == "past" and event.registration_status == "fully_booked":
            data["registration_note"] = PAST_FULLY_BOOKED
        if data["state"] in {"past", "cancelled"}:
            # Past ticket windows stay on the tickets operation, not in event lists
            # or next/upcoming answers.
            data["offers"] = []
        titles = {
            s.speaker_id: s.title
            for s in self.catalogue.sessions
            if s.event_id == event.id and s.speaker_id
        }
        lineup = [
            {
                "speaker_id": sp.id,
                "name": sp.name,
                "role": sp.role,
                "company": sp.company,
                **(
                    {"talk_title": None, "talk_status": ANNOUNCING_SOON}
                    if not event.talks_announced
                    else {"talk_title": titles.get(sp.id) or sp.talk_title}
                ),
            }
            for sp in self.catalogue.speakers
            if event.id in sp.event_ids
        ]
        if lineup:
            data["lineup"] = lineup
        gallery = [t for t in self.catalogue.talks if t.event_id == event.id and t.gallery]
        links = self.catalogue.site_links
        if gallery and links:
            data["gallery_url"] = str(
                links.london_videos if gallery[0].gallery == "london" else links.gallery
            )
            data["gallery_count"] = len(gallery)
        return data

    def matching_events(self, request):
        return [
            e
            for e in self.catalogue.events
            if (not request.event_id or e.id == request.event_id)
            and (not request.city or e.city.casefold() == request.city.casefold())
            and (not request.upcoming or self.state(e) == "upcoming")
            and (not request.past or self.state(e) == "past")
        ]

    def speaker_map(self) -> dict[str, Speaker]:
        return {s.id: s for s in self.catalogue.speakers}

    def session_map(self) -> dict[str, Session]:
        return {s.id: s for s in self.catalogue.sessions}

    def past_live_answer(self, request: Request, event: Event, now, current) -> Result:
        """Now/next after the event: past tense, never 'Now:' or 'Next:'."""
        day = long_date(event.date)
        agenda_url = next(
            (
                str(self.sources[i].url)
                for s in self.catalogue.sessions
                if s.event_id == event.id
                for i in s.source_ids
                if i in self.sources
            ),
            None,
        )
        base = {"event_id": event.id, "state": "past", "as_of": now.isoformat()}
        if request.operation == "now" and request.at is not None:
            at = f"{now:%H:%M}"
            if current:
                payload = self.talk_payload(current)
                by = payload.get("speaker_name")
                answer = f"At {at} on {day}: {current.title}" + (
                    f" (presented by {by})." if by else "."
                )
                return self.result(
                    answer,
                    {**base, "heading": f"At {at} on {day}", "session": payload},
                    current.source_ids,
                )
            return self.result(
                f"Nothing was scheduled at {at} on {day} in the published agenda.",
                {**base, "session": None},
                event.source_ids,
                status="not_found",
            )
        return self.result(
            f"{event.title} ended on {day}. Nothing is on now or next. "
            f"See the published agenda"
            + (f" at {agenda_url}" if agenda_url else "")
            + f" or run agenteng agenda {event.id}.",
            {**base, "session": None, "agenda_url": agenda_url},
            event.source_ids,
        )

    def talk_payload(self, session: Session) -> dict:
        speaker = self.speaker_map().get(session.speaker_id) if session.speaker_id else None
        payload = session.model_dump(mode="json")
        if speaker:
            payload.update(
                {
                    "speaker_name": speaker.name,
                    "speaker_role": speaker.role,
                    "speaker_company": speaker.company,
                    "abstract": speaker.abstract,
                    "talk_title": speaker.talk_title or session.title,
                    "disciplines": list(speaker.disciplines),
                    "speaker": speaker.model_dump(mode="json"),
                }
            )
        else:
            payload.setdefault("abstract", None)
            payload.setdefault("talk_title", session.title)
            payload.setdefault("disciplines", [])
        return payload

    TALK_STATUS = {
        "upcoming": "Upcoming",
        "recording-coming-soon": "Recording coming soon",
        "recorded": "Recorded",
    }

    def gallery_payload(self, talk) -> dict:
        """A talks.ts row (/gallery/<slug>), joined with its session when one exists."""
        session = None
        if talk.session_id:
            session = self.session_map().get(talk.session_id)
        elif talk.speaker and talk.event_id:
            session = next(
                (
                    s
                    for s in self.catalogue.sessions
                    if s.event_id == talk.event_id and s.speaker_id == talk.speaker.slug
                ),
                None,
            )
        payload = (
            self.talk_payload(session)
            if session
            else {
                "id": None,
                "event_id": talk.event_id,
                "title": talk.title,
                "talk_title": talk.title,
                "kind": talk.kind,
                "abstract": None,
                "disciplines": [],
                "speaker_name": talk.speaker.name if talk.speaker else None,
                "speaker_role": talk.speaker.role if talk.speaker else None,
                "speaker_company": talk.speaker.company if talk.speaker else None,
                "source_ids": [],
            }
        )
        payload["session_id"] = session.id if session else None
        payload.update(
            {
                "slug": talk.slug,
                "title": talk.title,
                "gallery_kind": talk.kind,
                "city": talk.city,
                "event_name": talk.event_name,
                "event_url": str(talk.event_url),
                "date": talk.date,
                "topics": list(talk.topics),
                "status": talk.status,
                "status_label": (
                    "Event recap" if talk.kind == "event-recap" else self.TALK_STATUS[talk.status]
                ),
                "youtube_id": talk.youtube_id,
                "video_url": (
                    f"https://www.youtube.com/watch?v={talk.youtube_id}"
                    if talk.youtube_id
                    else None
                ),
                "ai_generated": talk.ai_generated,
                "talk_url": str(talk.url),
                "gallery": talk.gallery,
                **({"summary": talk.summary} if talk.summary else {}),
                **({"recording_notice": talk.recording_notice} if talk.recording_notice else {}),
                "source_ids": list(dict.fromkeys([*talk.source_ids, *payload["source_ids"]])),
            }
        )
        if talk.ai_generated:
            payload["label"] = "AI-generated video, not a conference talk"
        if talk.transcript:
            payload["transcript"] = talk.transcript
        return payload

    def talks_result(self, request: Request, ids: set[str]) -> Result:
        """gallery mirrors /gallery (A2A last, opt-in); talks lists programme talks.

        talk (one item) looks in both, so any gallery slug, session ID or speaker ID works.
        """
        mode = request.operation
        pending = self.events.get(request.event_id or "")
        if pending and not pending.talks_announced and mode in {"talks", "gallery"}:
            return self.result(
                f"{pending.title}: talk topics and titles {ANNOUNCING_SOON}."
                + (f" Details: {pending.page_url}" if pending.page_url else ""),
                [],
                pending.source_ids,
            )
        gallery_mode = mode == "gallery"
        city = (request.city or "").casefold()
        online = city == "online"
        include_a2a = gallery_mode and (request.include_a2a or online) or mode == "talk"
        gallery_sessions = set()
        rows: list[dict] = []
        a2a_rows: list[dict] = []
        for talk in self.catalogue.talks:
            payload = self.gallery_payload(talk)
            if payload["session_id"]:
                gallery_sessions.add(payload["session_id"])
            if gallery_mode and not talk.gallery:
                continue
            if mode == "talks" and talk.kind != "talk":
                continue
            if talk.kind == "a2a":
                if include_a2a and not request.event_id and not request.speaker_id:
                    a2a_rows.append(payload)
                continue
            if online or (talk.event_id not in ids and talk.city.casefold() != city):
                continue
            if request.event_id and talk.event_id != request.event_id:
                continue
            rows.append(payload)
        if not online and not gallery_mode:
            for session in self.catalogue.sessions:
                if (
                    session.id not in gallery_sessions
                    and session.event_id in ids
                    and (session.kind == "talk" or session.speaker_id)
                ):
                    payload = self.talk_payload(session)
                    event_talks = [
                        t for t in self.catalogue.talks if t.event_id == session.event_id
                    ]
                    recordings = [t for t in event_talks if t.kind == "event-recording"]
                    # Only treat a single event recording as covering leftover talks
                    # when the event has no per-talk gallery items (meetup style).
                    if recordings and not any(t.kind == "talk" and t.gallery for t in event_talks):
                        payload["status_label"] = "In the event recording"
                        payload["recording_slug"] = recordings[0].slug
                    rows.append(payload)
        rows += a2a_rows
        if request.session_id:
            key = OLD_GALLERY_SLUGS.get(request.session_id, request.session_id)
            rows = [r for r in rows if key in {r.get("slug"), r.get("id"), r.get("session_id")}]
        if request.speaker_id:
            rows = [r for r in rows if r.get("speaker_id") == request.speaker_id]
        if request.topic:
            wanted = terms(request.topic)
            rows = [
                r
                for r in rows
                if wanted
                & terms(" ".join([*r.get("topics", []), *r.get("disciplines", []), r["title"]]))
            ]
        wanted = terms(request.query)
        if wanted:
            speakers = self.speaker_map()

            def score(r: dict) -> int:
                text = " ".join(
                    [
                        r.get("title") or "",
                        " ".join(r.get("topics") or []),
                        r.get("abstract") or "",
                        r.get("speaker_name") or "",
                        " ".join(
                            self.sources[i].text for i in r["source_ids"] if i in self.sources
                        ),
                        speakers[r["speaker_id"]].name if r.get("speaker_id") in speakers else "",
                    ]
                )
                return len(wanted & terms(text))

            scored = [(score(r), n, r) for n, r in enumerate(rows)]
            rows = [r for sc, n, r in sorted(scored, key=lambda x: (-x[0], x[1])) if sc]
        if request.operation == "talk":
            if not rows:
                return self.result("No published talk matched.", status="not_found")
            row = rows[0]
            if row.get("gallery_kind") == "event-recap":
                return self.result(f"Event recap: {row['title']}.", row, row["source_ids"])
            status = f" {row['status_label']}." if row.get("status_label") else ""
            return self.result(f"Talk: {row['title']}.{status}", row, row["source_ids"])
        rows = rows[: request.limit]
        if gallery_mode:
            answer = f"{len(rows)} gallery item(s)."
            if any(r.get("gallery") == "london" for r in rows) and self.catalogue.site_links:
                answer += (
                    f" AgentEng London 2026 recordings: {self.catalogue.site_links.london_videos}"
                )
        else:
            answer = f"{len(rows)} published talk(s)."
        if any(r.get("ai_generated") for r in rows):
            answer += " A2A talks are listed last and are separate from the speaker programme."
            if self.catalogue.a2a_talks:
                answer += " " + self.catalogue.a2a_talks.disclaimer
        return self.result(
            answer,
            rows,
            [i for r in rows for i in r["source_ids"]],
            status="ok" if rows else "not_found",
        )

    def site_disciplines(self, result: Result) -> None:
        """All site disciplines (disciplines.ts), with directory tool counts where listed."""
        if not self.catalogue.disciplines:
            return
        listed = {row["id"]: row for row in result.data.get("items", [])}
        rows = []
        for d in self.catalogue.disciplines:
            row = {"id": d.id, "name": d.title, "short": d.short, "description": d.description}
            if d.principles:
                row["principles"] = d.principles
            if d.origin:
                row["origin"] = {"label": d.origin.label, "href": str(d.origin.href)}
            if d.id in listed:
                row.update(
                    tool_count=listed[d.id]["tool_count"],
                    total_tool_count=listed[d.id]["total_tool_count"],
                    in_directory=True,
                )
            else:
                row.update(
                    tool_count=None,
                    total_tool_count=None,
                    in_directory=False,
                    note="no tool listings yet",
                )
            rows.append(row)
        result.data["items"] = rows
        missing = [r["name"] for r in rows if not r["in_directory"]]
        result.answer = (
            f"{len(rows)} agent-engineering disciplines from the conference site; "
            f"{len(rows) - len(missing)} have tool listings. Tools can appear in several disciplines."
        )
        if missing:
            result.answer += f" {' and '.join(missing)}: no tool listings yet."
        credits = [r for r in rows if r.get("origin")]
        if credits:
            result.answer += " " + " ".join(
                f"{r['name']}: {r['origin']['label']} ({r['origin']['href']})." for r in credits
            )
        with_principles = [r for r in rows if r.get("principles")]
        if with_principles:
            result.answer += " " + " ".join(
                f"{r['name']} principles: {r['principles']}" for r in with_principles
            )

    from .tool_directory import SITE_ONLY_DISCIPLINES

    AMBIGUOUS_DISCIPLINE_IDS = {
        "code",
        "search",
        "loop",
        "memory",
        "eval",
        "prompt",
        "context",
        "graph",
        "protocol",
    }

    def participate_event(self, event_id: str, email: str, contact_id: str) -> Result:
        """Speaking policy and organiser contact for one edition (`participate --london-2027`)."""
        event = self.events.get(event_id)
        if event is None:
            return self.result(
                f"Unknown event_id {event_id}. List event IDs with `agenteng events`.",
                {},
                status="not_found",
            )
        speaking = self.sources.get("speaking-" + event_id)
        policy = (
            speaking.text
            if speaking
            else "No speaking policy is published for this edition in this snapshot."
        )
        answer = (
            f"{event.title}: {policy} AgentEng provides public information only and accepts "
            "no submissions; contact the organizer yourself."
        )
        if not speaking:
            answer += f" Organizer contact: {email}."
        return self.result(
            answer,
            {
                "event_id": event_id,
                "speaker_submission_status": event.speaker_submission_status,
                "speaking_policy": speaking.text if speaking else None,
                "organizer_email": email,
                "contact_url": "mailto:" + email,
                "automated_submission_available": False,
                "privacy_guidance": "Share only the information needed for a reply. Keep private "
                "proposals and contact details out of public GitHub issues.",
            },
            [*([speaking.id] if speaking else []), contact_id, *event.source_ids],
        )

    def discipline_aliases(self) -> dict[str, str]:
        """Directory IDs plus site-only IDs (factory, decision, frontier, goal, verification) and aliases."""
        from .tool_directory import DISCIPLINES

        aliases = {
            "evaluation": "eval",
            "evals": "eval",
            "coding": "code",
            "factories": "factory",
            "decisions": "decision",
            "goals": "goal",
            **{d: d for d in DISCIPLINES},
            **{d: d for d in self.SITE_ONLY_DISCIPLINES},
        }
        for disc in self.catalogue.disciplines:
            aliases[disc.id] = disc.id
            aliases[disc.short.casefold()] = disc.id
        return aliases

    def named_discipline(self, plain: str):
        """The site discipline a question names, or None when the wording is too ambiguous."""
        for disc in self.catalogue.disciplines:
            title = disc.title.casefold()
            if title in plain or f"{disc.id} engineering" in plain:
                return disc
            if disc.id in self.AMBIGUOUS_DISCIPLINE_IDS:
                continue
            if re.search(rf"\b{re.escape(disc.id)}\b", plain):
                return disc
        return None

    def discipline_answer(self, request: Request):
        """Definition, principles and origin for a named site discipline."""
        disc = self.named_discipline(request.query.casefold())
        if disc is None:
            return None
        row = {
            "id": disc.id,
            "name": disc.title,
            "short": disc.short,
            "description": disc.description,
        }
        if disc.principles:
            row["principles"] = disc.principles
        if disc.origin:
            row["origin"] = {"label": disc.origin.label, "href": str(disc.origin.href)}
        in_directory = disc.id not in self.SITE_ONLY_DISCIPLINES
        if not in_directory:
            row["note"] = "no tool listings yet"
            row["in_directory"] = False
        else:
            row["in_directory"] = True
        parts = [f"{disc.title}: {disc.description}"]
        if disc.principles:
            parts.append(f"Principles: {disc.principles}")
        if disc.origin:
            parts.append(f"{disc.origin.label} ({disc.origin.href}).")
        if not in_directory:
            parts.append("No tool listings yet.")
        return self.result(" ".join(parts), row, [])

    def default_live_event_id(self, request: Request) -> str | None:

        if request.event_id:
            return request.event_id
        scoped = self.matching_events(request)
        timed_ids = {s.event_id for s in self.catalogue.sessions if s.start and s.end}
        live = [
            e
            for e in scoped
            if self.state(e) in {"upcoming", "ongoing"} and e.start and e.end and e.id in timed_ids
        ]
        if len(live) == 1:
            return live[0].id
        day = [
            e
            for e in scoped
            if e.date_precision == "day"
            and e.start
            and e.end
            and e.id in timed_ids
            and self.state(e) != "cancelled"
        ]
        if len(day) == 1:
            return day[0].id
        london = next((e for e in day if e.id == "agenteng-london-2026"), None)
        return london.id if london else (day[0].id if day else None)

    def default_conference(self) -> Event | None:
        """The one upcoming or ongoing conference with a published day guide (London 2026)."""
        guide = self.catalogue.guide
        event = self.events.get(guide.event_id) if guide else None
        if event and self.state(event) in {"upcoming", "ongoing"}:
            return event
        return None

    def named_city(self, request: Request) -> str | None:
        plain = request.query.casefold()
        city = request.city or next((c for c in CITIES if c.casefold() in plain), None)
        if not city and re.search(r"\bsf\b", plain):
            city = "San Francisco"
        return city

    def conferences(self, city: str | None = None) -> list[Event]:
        """Flagship AgentEng editions (not meetups), optionally for one city."""
        return [
            e
            for e in self.catalogue.events
            if e.id.startswith(CONFERENCE_ID_PREFIX)
            and (not city or e.city.casefold() == city.casefold())
        ]

    def ahead_conferences(self, city: str | None = None) -> list[Event]:
        return sorted(
            (e for e in self.conferences(city) if self.state(e) in {"upcoming", "ongoing"}),
            key=lambda e: (e.date, e.id),
        )

    def unannounced(self, ids) -> bool:
        """True when every event in scope has not published talk topics or titles."""
        known = [self.events[i] for i in ids if i in self.events]
        return bool(known) and all(not e.talks_announced for e in known)

    def speaker_row(self, speaker: Speaker, mask: bool) -> dict:
        row = speaker.model_dump(mode="json")
        if mask:
            row.update(talk_title=None, abstract=None, talk_status=ANNOUNCING_SOON)
        return row

    def event_brief(self, event: Event) -> str:
        """One line: title, date and venue."""
        label = long_date(event.date)
        if event.id == "agenteng-sf-2027" and event.date_precision == "month":
            label += " (date TBC)"
        return f"{event.title}, {label}, {event.venue}"

    def upcoming_first(self, result: Result) -> Result:
        """Events answers lead with what is next; past events follow in date order."""
        rows = result.data
        if not (isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows)):
            return result
        ordered = sorted(rows, key=lambda r: r.get("state") not in {"upcoming", "ongoing"})
        if ordered[0].get("state") not in {"upcoming", "ongoing"}:
            return result
        first = self.events.get(ordered[0].get("id"))
        answer = result.answer
        if first and not answer.startswith("Next:"):
            answer = f"{answer} Next: {self.event_brief(first)}."
        return result.model_copy(update={"data": ordered, "answer": answer})

    def event_summary(self, event: Event) -> str:
        """Plain answer for an upcoming edition: date, venue, format, programme, speakers."""
        parts = [f"{event.title} is {date_phrase(event)} at {event.venue}."]
        for note in (event.format_note, event.programme_note):
            if note:
                parts.append(note)
        lineup = [s for s in self.catalogue.speakers if event.id in s.event_ids]
        if lineup:
            parts.append(
                "Confirmed speakers: "
                + ", ".join(f"{s.name} ({s.company})" if s.company else s.name for s in lineup)
                + "."
            )
        if event.registration_note:
            parts.append(event.registration_note.rstrip(".") + ".")
        if event.page_url:
            parts.append(f"Details: {event.page_url}")
        return " ".join(parts)

    def edition_event(self, plain: str) -> Event | None:
        """The flagship edition a question names by city and year ('London 2027')."""
        years = set(re.findall(r"\b(20\d\d)\b", plain))
        if not years:
            return None
        sf = bool(re.search(r"\bsf\b|san francisco", plain))
        london = "london" in plain
        city = "London" if london and not sf else "San Francisco" if sf and not london else None
        if not city:
            return None
        return next(
            (
                e
                for e in sorted(self.conferences(city), key=lambda e: e.date)
                if e.date[:4] in years
            ),
            None,
        )

    def edition_answer(self, request: Request, plain: str) -> Result | None:
        """Questions that name an edition: London 2027 facts, and London 2026 venue and date."""
        event = self.edition_event(plain)
        if event is None:
            return None
        state = self.state(event)
        venue = bool(VENUE_INTENT.search(plain))
        when = bool(DATE_INTENT.search(plain))
        if state == "past":
            guide = self.catalogue.guide
            if not (venue or when) or not guide or guide.event_id != event.id:
                return None
            text = f"{event.title} took place {held_phrase(event)} at {event.venue}."
            if venue and guide.venue:
                text += f" {guide.venue.getting_there}"
            return self.result(
                text,
                {
                    "event_id": event.id,
                    "state": "past",
                    "venue": event.venue,
                    "getting_there": guide.venue.getting_there if guide.venue else None,
                },
                guide.venue.source_ids if guide.venue else event.source_ids,
            )
        if state not in {"upcoming", "ongoing"}:
            return None
        scope = request.model_copy(update={"event_id": event.id, "city": None, "query": ""})
        if SPEAKER_INTENT.search(plain) and not venue:
            return self.lookup(scope.model_copy(update={"operation": "speakers"}))
        if AGENDA_INTENT.search(plain) and not venue:
            return self.lookup(scope.model_copy(update={"operation": "agenda"}))
        if REGISTRATION_INTENT.search(plain):
            return self.lookup(scope.model_copy(update={"operation": "tickets"}))
        if venue and not when:
            return self.lookup(scope.model_copy(update={"operation": "venue"}))
        return self.lookup(scope.model_copy(update={"operation": "event"}))

    def past_conference(self) -> Event | None:
        """The guide event once it is over, while no other day-guide conference is upcoming."""
        guide = self.catalogue.guide
        event = self.events.get(guide.event_id) if guide else None
        return event if event and self.state(event) == "past" else None

    def past_event_day_answer(self, request: Request, query_terms: set[str]) -> Result | None:
        """After the event: doors and ticket questions answer in the past tense."""
        event = self.past_conference()
        guide = self.catalogue.guide
        if not event or not guide:
            return None
        city = self.named_city(request)
        if request.event_id and request.event_id != event.id:
            return None
        if city and city.casefold() != event.city.casefold():
            return None
        plain = request.query.casefold()
        held = f"{event.title} took place {held_phrase(event)} at {event.venue}."
        timed = self.time_answer(request, event, plain)
        if timed is not None:
            return timed
        speaker = (
            None
            if re.search(r"\b(?:session|talk|start|starts|time|when|where|presenting)\b", plain)
            else self.speaker_named(plain, event.id)
        )
        if speaker is not None:
            return self.lookup(Request(operation="speaker", speaker_id=speaker.id))
        if query_terms & {"ticket", "tickets", "sold", "buy", "booked", "register", "registration"}:
            return self.lookup(Request(operation="tickets", event_id=event.id))
        if query_terms & {"agenda", "programme", "program", "schedule", "running"}:
            return self.lookup(
                Request(operation="agenda", event_id=event.id, limit=request.limit or 20)
            )
        times = query_terms & {"doors", "arrival", "arrive", "arriving", "checkin"} or (
            re.search(r"\bwhat time\b|\b(?:open|opens|start|starts|begin|begins)\b", plain)
            and not re.search(r"\b(?:talk|talks|session|sessions|speaker|next)\b", plain)
        )
        venue = guide.venue
        if times and venue:
            return self.result(
                f"{event.title} took place {held_phrase(event)} at {event.venue}. "
                f"Doors opened at {venue.doors} and the programme started at "
                f"{venue.programme_starts.replace(' sharp', '')}.",
                {
                    "event_id": event.id,
                    "state": "past",
                    "facts": [f.model_dump() for f in guide.facts],
                    "day_guide_url": str(guide.url),
                },
                [i for i in ("guide", "guide-arriving") if i in self.sources],
            )
        directions = query_terms & {"directions", "venue", "everyman", "address", "located"} or (
            re.search(r"\bget (?:to|there)\b", plain)
        )
        if directions and venue:
            return self.result(
                f"{held} {venue.getting_there}",
                {
                    "event_id": event.id,
                    "state": "past",
                    "venue": event.venue,
                    "getting_there": venue.getting_there,
                    "walk_video_url": str(venue.walk_video_url) if venue.walk_video_url else None,
                },
                venue.source_ids,
            )
        topic = next((sid for sid, pattern in GUIDE_TOPICS if re.search(pattern, plain)), None)
        if topic and topic != "help" and topic in {s.id for s in guide.sections}:
            return self.result(
                f"{held} The day guide is kept for reference at {guide.url}#{topic}.",
                {
                    "event_id": event.id,
                    "state": "past",
                    "section": topic,
                    "day_guide_url": str(guide.url),
                },
                [i for i in (f"guide-{topic}",) if i in self.sources],
            )
        return None

    def event_day_answer(self, request: Request, query_terms: set[str]) -> Result | None:
        """Doors, directions, registration desk and ticket questions for the guide event.

        With no city named, questions default to the single upcoming conference while it
        is upcoming or today. A named San Francisco question is left to the normal routes.
        """
        guide = self.catalogue.guide
        default = self.default_conference()
        if not guide or not default:
            return self.past_event_day_answer(request, query_terms)
        city = self.named_city(request)
        if request.event_id and request.event_id != default.id:
            return None
        if city and city.casefold() != default.city.casefold():
            return None
        plain = request.query.casefold()
        sections = {s.id: s for s in guide.sections}
        venue = guide.venue

        def section_payload(*ids):
            return [sections[i].model_dump(mode="json") for i in ids if i in sections]

        def cite(*ids):
            return [i for i in ids if i in self.sources]

        venue_ids = venue.source_ids if venue else []
        timed = self.time_answer(request, default, plain)
        if timed is not None:
            return timed
        speaker = (
            None
            if re.search(r"\b(?:session|talk|start|starts|time|when|where|presenting)\b", plain)
            else self.speaker_named(plain, default.id)
        )
        if speaker is not None:
            return self.lookup(Request(operation="speaker", speaker_id=speaker.id))
        if re.search(r"\bwhere\b.*\b(?:registration|register|check[- ]?in|badges?)\b", plain) or (
            re.search(r"\b(?:registration desk|check[- ]?in desk)\b", plain)
        ):
            where = venue.registration if venue else ""
            first = sections["registration"].paragraphs[0] if "registration" in sections else ""
            rest = " ".join(re.split(r"(?<=\.)\s+", first)[1:]) if where else first
            return self.result(
                f"{where} {rest}".strip(),
                {
                    "event_id": default.id,
                    "registration": where,
                    "sections": section_payload("registration"),
                    "day_guide_url": str(guide.url),
                },
                cite(*venue_ids, "guide-registration"),
            )
        topic = next((sid for sid, pattern in GUIDE_TOPICS if re.search(pattern, plain)), None)
        if topic == "help" and query_terms & {
            "proposal",
            "proposals",
            "propose",
            "talk",
            "sponsor",
        }:
            topic = None
        if topic and topic in sections:
            row = sections[topic]
            answer = " ".join(row.paragraphs)
            data = {
                "event_id": default.id,
                "section": topic,
                "sections": section_payload(topic),
                "day_guide_url": str(guide.url),
            }
            if topic == "help":
                data["help"] = guide.help.model_dump(mode="json")
                answer += " " + "; ".join(f"{link.label}: {link.url}" for link in guide.help.online)
            return self.result(answer, data, cite(f"guide-{topic}"))
        ticket_words = {
            "ticket",
            "tickets",
            "sold",
            "buy",
            "booked",
            "price",
            "prices",
            "cost",
            "availability",
            "register",
            "registration",
        }
        if query_terms & ticket_words:
            return self.lookup(
                Request(operation="tickets", event_id=default.id, limit=request.limit)
            )
        times = query_terms & {"doors", "arrival", "arrive", "arriving", "checkin", "early"} or (
            re.search(r"\bwhat time\b|\b(?:open|opens|start|starts|begin|begins)\b", plain)
            and not re.search(r"\b(?:talk|talks|session|sessions|speaker|next)\b", plain)
        )
        if times and venue:
            return self.result(
                f"Doors {venue.doors}. Arrive {venue.arrive}, be seated by {venue.seated_by}; "
                f"the programme starts {venue.programme_starts}. {default.venue}.",
                {
                    "event_id": default.id,
                    "facts": [f.model_dump() for f in guide.facts],
                    "sections": section_payload("arriving"),
                    "day_guide_url": str(guide.url),
                },
                cite("guide", "guide-arriving"),
            )
        directions = query_terms & {
            "directions",
            "venue",
            "everyman",
            "station",
            "tube",
            "elizabeth",
            "jubilee",
            "dlr",
            "address",
            "located",
            "location",
            "walk",
        } or re.search(
            r"\bget (?:to|there)\b|\bhow (?:do|can|should) (?:i|we|you) find (?:it|the|everyman)\b",
            plain,
        )
        if directions and venue:
            return self.result(
                f"{default.venue}. "
                + (
                    f"Best way in: {venue.best_way_in} "
                    if venue.best_way_in
                    else f"{venue.getting_there} "
                )
                + f"Walk video: {venue.walk_video_url}",
                {
                    "event_id": default.id,
                    "venue": default.venue,
                    "best_way_in": venue.best_way_in,
                    "getting_there": venue.getting_there,
                    "walk_video_url": str(venue.walk_video_url) if venue.walk_video_url else None,
                    "registration": venue.registration,
                    "sections": section_payload("getting-here"),
                    "day_guide_url": str(guide.url),
                },
                cite(*venue_ids, "guide-getting-here"),
            )
        return None

    def speaker_named(self, plain: str, event_id: str) -> Speaker | None:
        """A published speaker whose full name (or unique surname) appears in the question."""
        speakers = [s for s in self.catalogue.speakers if event_id in s.event_ids]
        full = [s for s in speakers if s.name.casefold() in plain]
        if len(full) == 1:
            return full[0]
        surname = [
            s
            for s in speakers
            if len(s.name.split()) > 1
            and re.search(rf"\b{re.escape(s.name.split()[-1].casefold())}\b", plain)
        ]
        return surname[0] if len(surname) == 1 else None

    def time_answer(self, request: Request, event: Event, plain: str) -> Result | None:
        """Next talk, what's on now and 'who is speaking at HH:MM' for the default event."""
        clock = re.search(r"\b(?:at\s+)?([01]?\d|2[0-3])[:.]([0-5]\d)\b", plain)
        if clock and re.search(r"\b(?:speak\w*|talk\w*|on|session|happening|presenting)\b", plain):
            local = datetime.fromisoformat(
                f"{event.date}T{int(clock.group(1)):02d}:{clock.group(2)}:00"
            ).replace(tzinfo=ZoneInfo(event.timezone))
            return self.lookup(Request(operation="now", event_id=event.id, at=local))
        if re.search(
            r"\bnext (?:talk|session|speaker|up)\b|\bwhat'?s next\b|\bwhat is next\b|\bup next\b",
            plain,
        ):
            return self.lookup(Request(operation="next", event_id=event.id))
        if re.search(
            r"\bwhat'?s on now\b|\bwhat is on now\b|\bhappening now\b|\bon stage now\b|"
            r"\bcurrent (?:talk|session)\b|\bwho is speaking now\b",
            plain,
        ):
            return self.lookup(Request(operation="now", event_id=event.id))
        return None

    def lookup(self, request: Request) -> Result:
        if request.event_id and request.event_id in EVENT_ALIASES:
            request = request.model_copy(update={"event_id": EVENT_ALIASES[request.event_id]})
        if request.operation == "chat":
            return self.lookup(Request(operation="ask", query=request.query, limit=request.limit))
        if request.operation in TOOL_OPERATIONS:
            result = self.tool_directory.lookup(request, self.clock(), self.settings.max_age_hours)
            if request.operation == "disciplines" and isinstance(result.data, dict):
                self.site_disciplines(result)
            return result
        if request.event_id and request.event_id not in self.events:
            return self.result(
                "Unknown event_id. Use events to list published event IDs.", status="not_found"
            )
        if request.operation == "updates":
            return self.updates_result(request)
        if request.operation == "discover":
            from .discovery import coming_label, discovery, featured_events

            answer = "Agent Engineering HQ runs AgentEng conferences and technical events in London and San Francisco."
            nxt = self.catalogue.site_links.next_event if self.catalogue.site_links else None
            if request.city:
                ahead = [
                    e
                    for e in featured_events(self)
                    if e.city.casefold() == request.city.casefold()
                    and self.state(e) in {"upcoming", "ongoing"}
                ]
                if ahead:
                    answer += f" Next in {ahead[0].city}: {self.event_brief(ahead[0])}."
                if nxt and request.city.casefold() in nxt.name.casefold():
                    answer += f" {nxt.name} is {coming_label(nxt)}: {nxt.url}"
            else:
                ahead = sorted(
                    (e for e in featured_events(self) if self.state(e) in {"upcoming", "ongoing"}),
                    key=lambda e: (e.date, e.id),
                )
                if ahead:
                    answer += f" Next: {self.event_brief(ahead[0])}."
            return self.result(
                answer,
                discovery(self, request.city),
                (["hq"] if "hq" in self.sources else [])
                + [
                    i
                    for e in featured_events(self)
                    if not request.city or e.city.casefold() == request.city.casefold()
                    for i in e.source_ids
                ],
            )
        if request.operation == "participate":
            contact = self.sources.get("contact")
            address = (
                re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", contact.text) if contact else None
            )
            if not address:
                return self.result(
                    "No public organizer contact is available in this catalogue.",
                    status="unavailable",
                )
            email = address.group()
            if request.event_id:
                return self.participate_event(request.event_id, email, contact.id)
            return self.result(
                f"To discuss a talk or event idea, contact the organizer yourself at {email}. "
                "Ideas are for possible consideration; no review deadline, response, acceptance "
                "or event is guaranteed. AgentEng provides public information only and accepts no "
                "submissions. London 2026 has an invited programme and no public CFP.",
                {
                    "organizer_email": email,
                    "contact_url": "mailto:" + email,
                    "automated_submission_available": False,
                    "private_intake_enabled": False,
                    "participant_credential_required": False,
                    "organizer": "Agent Engineering HQ",
                    "cities": ["London", "San Francisco"],
                    "offline_drafting_available": False,
                    "current_event_policy": "London 2026 has an invited programme and no public CFP. "
                    "No San Francisco public CFP is announced in this snapshot. "
                    "Future-event ideas are for possible consideration.",
                    "privacy_guidance": "Share only the information needed for a reply. Keep private "
                    "proposals and contact details out of public GitHub issues.",
                },
                [contact.id],
            )
        if request.operation == "a2a-talks":
            return self.a2a_talks_result(request.topic or request.query)
        if request.operation == "learn":
            from .learning import learn as learn_resources

            return learn_resources(self, request)
        if request.operation == "decision":
            from .decision import lookup as decision_lookup

            return decision_lookup(self, request)
        if request.operation == "factory":
            from .factory import lookup as factory_lookup

            return factory_lookup(self, request)
        if request.operation == "verify":
            from .verify import lookup as verify_lookup

            return verify_lookup(self, request)
        if request.operation == "ask":
            from .chat_context import focused_search, published_talk_answer

            if A2A_TALKS_QUESTION.search(request.query) and A2A_TALKS_WORDS.search(request.query):
                return self.a2a_talks_result("")

            if RECORDED_QUESTION.search(request.query):
                faq = next(
                    (
                        f
                        for f in self.catalogue.faqs
                        if re.search(r"\brecorded\b", f.question, re.I)
                    ),
                    None,
                )
                if faq:
                    return self.result(faq.answer, faq.model_dump(mode="json"), faq.source_ids)

            edition = self.edition_answer(request, request.query.casefold())
            if edition is not None:
                return edition

            if terms(request.query) & {"travel", "accommodation", "visa", "visas"}:
                return focused_search(self, request.query, request.limit, allow_faq=True)

            query_terms = terms(request.query)
            if (
                not request.event_id
                and not request.city
                and query_terms & {"updates", "update", "news", "announcements", "announcement"}
            ):
                return self.lookup(Request(operation="updates"))
            event_day = self.event_day_answer(request, query_terms)
            if event_day is not None:
                return event_day
            talk_answer = published_talk_answer(self, request)
            if talk_answer is not None:
                return talk_answer
            if (
                not request.event_id
                and not request.city
                and query_terms
                & {"learn", "learning", "tutorial", "resources", "guide", "practices"}
                and not query_terms & {"day", "arriving", "doors", "venue", "lunch", "seating"}
            ):
                from .learning import DISCIPLINE_GUIDES

                matched_disc = next(
                    (d for d in DISCIPLINE_GUIDES if d in query_terms),
                    None,
                )
                if matched_disc or query_terms & {"learn", "learning", "resources", "practices"}:
                    return self.lookup(
                        Request(
                            operation="learn", discipline=matched_disc, query=matched_disc or ""
                        )
                    )
            from .verify import ask_route

            verify_request = ask_route(request.query, query_terms)
            if verify_request is not None and not request.event_id and not request.city:
                return self.lookup(verify_request)
            definition = re.search(
                r"\b(?:what(?:'s| is| are)|explain|define|tell me about|describe)\b",
                request.query,
                re.I,
            )
            named = self.named_discipline(request.query.casefold())
            if (
                named
                and not request.event_id
                and not request.city
                and (
                    definition
                    or not (
                        query_terms
                        & {
                            "tools",
                            "tool",
                            "frameworks",
                            "libraries",
                            "tickets",
                            "agenda",
                            "speakers",
                            "conference",
                            "events",
                        }
                    )
                )
            ):
                found = self.discipline_answer(request)
                if found is not None:
                    return found
            if (
                not request.event_id
                and not request.city
                and query_terms & {"tools", "tool", "frameworks", "libraries"}
                and not query_terms
                & {
                    "proposal",
                    "proposals",
                    "submit",
                    "participate",
                    "speakers",
                    "speaker",
                    "speaking",
                    "tickets",
                    "ticket",
                    "agenda",
                    "events",
                    "conference",
                }
            ):
                aliases = self.discipline_aliases()
                discipline = next(
                    (aliases[word] for word in sorted(query_terms) if word in aliases), None
                )
                filler = {
                    "list",
                    "find",
                    "show",
                    "suggest",
                    "recommend",
                    "recommended",
                    "popular",
                    "best",
                    "top",
                    "good",
                    "any",
                    "tools",
                    "tool",
                    "frameworks",
                    "libraries",
                    "engineering",
                    "agent",
                    "agents",
                    "agenteng",
                    "available",
                    "some",
                    "all",
                    "use",
                    "using",
                    "do",
                    "you",
                    "we",
                    "my",
                    "our",
                    "in",
                    "on",
                    "to",
                    "get",
                    "give",
                    "need",
                    "want",
                    "should",
                    "would",
                    "could",
                    "help",
                    "looking",
                    *aliases,
                }
                routed = Request(
                    operation="tools",
                    discipline=discipline,
                    query=" ".join(sorted(query_terms - filler)),
                    limit=request.limit,
                )
                result = self.lookup(routed)
                if (
                    discipline
                    and routed.query
                    and isinstance(result.data, dict)
                    and result.data.get("total", 0) == 0
                ):
                    result = self.lookup(
                        Request(operation="tools", discipline=discipline, limit=request.limit)
                    )
                return result
            if (
                re.search(r"\b(agent\s*[- ]?eng(?:ineering)?|agenteng)\b", request.query.casefold())
                and not (
                    query_terms
                    & {
                        "tickets",
                        "ticket",
                        "price",
                        "prices",
                        "agenda",
                        "schedule",
                        "speakers",
                        "speaker",
                        "speaking",
                        "recordings",
                        "proposal",
                        "propose",
                        "submit",
                        "participate",
                    }
                )
                and not request.event_id
            ):
                city = request.city or next(
                    (city for city in CITIES if city.casefold() in request.query.casefold()), None
                )
                if not city and re.search(r"\bsf\b", request.query.casefold()):
                    city = "San Francisco"
                return self.lookup(
                    request.model_copy(
                        update={"operation": "discover", "engine": "lookup", "city": city}
                    )
                )
            if query_terms & {
                "participate",
                "proposal",
                "proposals",
                "propose",
                "contribute",
            }:
                return self.lookup(
                    request.model_copy(update={"operation": "participate", "engine": "lookup"})
                )
            city = request.city or next(
                (
                    e.city
                    for e in self.catalogue.events
                    if e.city.casefold() in request.query.casefold()
                ),
                None,
            )
            if not city and re.search(r"\bsf\b", request.query.casefold()):
                city = "San Francisco"
            scope = self.matching_events(request.model_copy(update={"city": city}))
            current = sorted(
                (e for e in scope if self.state(e) in {"upcoming", "ongoing"}),
                key=lambda e: (e.date, e.id),
            )
            guide = self.default_conference()
            # Prefer the day-guide conference when it is in scope, even if the
            # question named the city and another meetup in that city is also upcoming.
            default = (
                guide if guide and (not city or guide.city.casefold() == city.casefold()) else None
            )
            # The day-guide conference stays the default for tickets, agenda,
            # speakers and similar questions, even when a later meetup is current.
            recent = self.past_conference()
            if recent and city and city.casefold() != recent.city.casefold():
                recent = None
            target = (
                request.event_id
                or (default.id if default else None)
                or (recent.id if recent else None)
                or (current[0].id if current and (len(current) == 1 or city) else None)
            )
            operation = None
            if query_terms & {
                "ticket",
                "tickets",
                "price",
                "prices",
                "cost",
                "register",
                "registration",
            }:
                operation = "tickets"
            elif query_terms & {"agenda", "schedule", "programme"}:
                operation = "agenda"
            elif query_terms & {"speakers", "speaker", "speaking", "lineup"}:
                operation = "speakers"
            elif query_terms & {"recording", "recordings", "videos"}:
                operation = "recordings"
            elif query_terms & {
                "when",
                "where",
                "date",
                "dates",
                "venue",
                "events",
                "conference",
                "conferences",
            }:
                # 'when'/'where' are stop words in search but valid intent markers.
                operation = "events"
            elif re.search(r"\b(when|where)\b", request.query.casefold()):
                operation = "events"
            if (
                operation == "events"
                and not request.event_id
                and not default
                and query_terms & {"conference", "conferences"}
            ):
                ahead = self.ahead_conferences(city)
                held = sorted(
                    (e for e in self.conferences(city) if e not in ahead),
                    key=lambda e: (e.date, e.id),
                    reverse=True,
                )
                ordered = [*ahead, *held][: request.limit]
                if ordered:
                    lead = ordered[0]
                    answer = (
                        f"Next: {self.event_brief(lead)}."
                        if ahead
                        else f"{lead.title} took place {held_phrase(lead)} at {lead.venue}."
                    )
                    return self.result(
                        answer,
                        [self.event_data(e) for e in ordered],
                        [i for e in ordered for i in e.source_ids],
                    )
            if operation:
                if operation in {"tickets", "agenda"} and not target:
                    return self.result(
                        "Choose an event_id to read its ticket terms or agenda.",
                        [self.event_data(e) for e in current],
                        [i for e in current for i in e.source_ids],
                        status="unavailable",
                    )
                routed = request.model_copy(
                    update={
                        "operation": operation,
                        "engine": "lookup",
                        "event_id": target
                        if operation in {"tickets", "agenda"}
                        or (operation == "events" and "conference" in query_terms)
                        else request.event_id,
                        "city": city,
                        "upcoming": bool(query_terms & {"next", "upcoming"}),
                    }
                )
                if operation == "speakers":
                    intent_words = {
                        "who",
                        "speakers",
                        "speaker",
                        "speaking",
                        "lineup",
                        "show",
                        "list",
                        "in",
                        "at",
                        "on",
                        "from",
                        "agenteng",
                        "agent",
                        "engineering",
                        "conference",
                    }
                    routed = routed.model_copy(
                        update={
                            "query": " ".join(
                                sorted(query_terms - intent_words - terms(city or ""))
                            )
                        }
                    )
                if operation == "events":
                    return self.upcoming_first(self.lookup(routed))
                return self.lookup(routed)
        events = self.matching_events(request)
        ids = {e.id for e in events}
        if request.operation in {"events", "event"}:
            rows = sorted(events, key=lambda e: (e.date, e.id))
            if request.latest and rows:
                held = [e for e in rows if self.state(e) in {"past", "ongoing"}]
                pool = held or rows
                rows = [max(pool, key=lambda e: (e.date, e.id))]
            rows = rows[: request.limit]
            answer = f"{len(rows)} published event(s)."
            ahead = [e for e in rows if self.state(e) in {"upcoming", "ongoing"}]
            if len(rows) == 1 and ahead and (ahead[0].venue_details or ahead[0].programme_note):
                answer = self.event_summary(ahead[0])
            elif len(rows) == 1 and ahead:
                page = f" ({ahead[0].page_url})" if ahead[0].page_url else ""
                answer = f"{self.event_brief(ahead[0])}{page}."
            elif request.upcoming and ahead:
                answer = f"{len(rows)} upcoming event(s). Next: {self.event_brief(ahead[0])}."
            return self.result(
                answer,
                [self.event_data(e) for e in rows],
                [s for e in rows for s in e.source_ids],
                status="ok" if rows else "not_found",
            )
        if request.operation == "speakers":
            rows = [s for s in self.catalogue.speakers if ids.intersection(s.event_ids)]
            if request.speaker_id:
                rows = [s for s in rows if s.id == request.speaker_id]
            wanted = terms(request.query)
            if wanted:
                rows = [
                    s
                    for s in rows
                    if wanted
                    & terms(
                        " ".join(
                            [
                                s.id,
                                s.name,
                                s.role,
                                s.company,
                                s.note or "",
                                s.talk_title or "",
                                s.abstract or "",
                                " ".join(s.disciplines),
                            ]
                        )
                    )
                ]
            rows = rows[: request.limit]
            mask = self.unannounced(ids)
            answer = f"{len(rows)} published speaker(s)."
            if mask and rows:
                only = self.events[next(iter(ids))] if len(ids) == 1 else None
                answer = (
                    f"{len(rows)} confirmed speaker(s)"
                    + (f" for {only.title}" if only else "")
                    + ": "
                    + ", ".join(
                        f"{s.name} ({', '.join(p for p in (s.company, s.role) if p)})" for s in rows
                    )
                    + f". Talk topics and titles: {ANNOUNCING_SOON}."
                )
            return self.result(
                answer,
                [self.speaker_row(s, mask) for s in rows],
                [i for s in rows for i in s.source_ids],
                status="ok" if rows else "not_found",
            )
        if request.operation == "speaker":
            speaker = self.speaker_map().get(request.speaker_id or "")
            if not speaker:
                return self.result(
                    "Unknown speaker_id. Use speakers to list published speaker IDs.",
                    status="not_found",
                )
            if ids and not ids.intersection(speaker.event_ids):
                return self.result(
                    "Speaker is not linked to the requested event filters.",
                    status="not_found",
                )
            talk = next(
                (
                    self.talk_payload(s)
                    for s in self.catalogue.sessions
                    if s.speaker_id == speaker.id and s.kind == "talk"
                ),
                None,
            )
            mask = self.unannounced(ids)
            data = self.speaker_row(speaker, mask)
            data["talk"] = None if mask else talk
            ahead = [
                self.events[i]
                for i in speaker.event_ids
                if i in self.events
                and not self.events[i].talks_announced
                and self.state(self.events[i]) in {"upcoming", "ongoing"}
            ]
            if mask or (ahead and not speaker.talk_title):
                answer = f"{speaker.name}: talk topic and title {ANNOUNCING_SOON}."
            else:
                answer = f"{speaker.name}: {speaker.talk_title or 'talk not announced'}."
            if ahead and not mask:
                answer += (
                    f" Confirmed for {ahead[0].title}"
                    + (f" (talk topic and title {ANNOUNCING_SOON})" if speaker.talk_title else "")
                    + "."
                )
            return self.result(answer, data, speaker.source_ids)
        if request.operation in {"talks", "talk", "gallery"}:
            return self.talks_result(request, ids)
        if request.operation == "faq":
            rows = list(self.catalogue.faqs)
            if request.event_id:
                rows = [f for f in rows if f.event_id in {None, request.event_id}]
            wanted = terms(request.query)
            if wanted:
                rows = [f for f in rows if wanted & terms(f.question + " " + f.answer)]
            rows = rows[: request.limit]
            return self.result(
                f"{len(rows)} FAQ entr{'y' if len(rows) == 1 else 'ies'}.",
                [f.model_dump(mode="json") for f in rows],
                [i for f in rows for i in f.source_ids],
                status="ok" if rows else "not_found",
            )
        if request.operation == "venue":
            event = self.events.get(request.event_id or "")
            if not event:
                return self.result("Unknown event_id.", status="not_found")
            accessibility = next(
                (
                    f
                    for f in self.catalogue.faqs
                    if "accessible" in f.question.casefold() and f.event_id in {None, event.id}
                ),
                None,
            )
            data = {
                "event_id": event.id,
                "venue": event.venue,
                "city": event.city,
                "timezone": event.timezone,
                "track": event.track or "single",
                "venue_tour_url": str(event.venue_tour_url) if event.venue_tour_url else None,
                "accessibility": accessibility.answer if accessibility else None,
                "start": event.start.isoformat() if event.start else None,
                "end": event.end.isoformat() if event.end else None,
            }
            source_ids = list(event.source_ids)
            guide = self.catalogue.guide
            if guide and guide.event_id == event.id and guide.venue:
                directions = guide.venue.model_dump(mode="json")
                source_ids.extend(directions.pop("source_ids"))
                directions.pop("address", None)
                past = self.state(event) == "past"
                if past:
                    # Doors, arrival times and on-the-day help only matter before the event.
                    for key in ("doors", "arrive", "seated_by", "programme_starts"):
                        directions.pop(key, None)
                data.update(directions)
                data["day_guide_url"] = str(guide.url)
                if not past:
                    data["help"] = guide.help.model_dump(mode="json")
            data["state"] = self.state(event)
            answer = f"Venue for {event.title}: {event.venue}."
            if event.venue_details:
                details = event.venue_details.model_dump(mode="json")
                data["venue_details"] = details
                data["latitude"] = details["latitude"]
                data["longitude"] = details["longitude"]
                data["getting_there"] = " ".join(details["travel"])
                if event.format_note:
                    data["format_note"] = event.format_note
                answer = f"{event.title} is at {event.venue}. {data['getting_there']}"
            if accessibility:
                source_ids.extend(accessibility.source_ids)
            return self.result(answer, data, source_ids)
        if request.operation == "sponsors":
            sponsors = list(self.catalogue.sponsors)
            if request.city:
                sponsors = [s for s in sponsors if s.city.casefold() == request.city.casefold()]
            contact = self.sources.get("sponsor-contact") or self.sources.get("contact")
            data = {
                "sponsors": [s.model_dump(mode="json") for s in sponsors],
                "support_options": [
                    s.model_dump(mode="json") for s in self.catalogue.support_options
                ],
                "sponsor_email": None,
                "note": (
                    "London 2026 lists practical support options rather than founding or title packages. "
                    "San Francisco events list published partners."
                ),
            }
            if contact:
                match = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", contact.text)
                if match:
                    data["sponsor_email"] = match.group()
            source_ids = [
                s.id for s in self.catalogue.sources if s.kind in {"sponsor", "sponsorship"}
            ]
            return self.result(
                f"{len(sponsors)} published sponsor(s); {len(self.catalogue.support_options)} support option(s).",
                data,
                source_ids or ([contact.id] if contact else []),
                status="ok" if sponsors or self.catalogue.support_options else "not_found",
            )
        if request.operation == "conduct":
            conduct = self.sources.get("code-of-conduct")
            faq = next(
                (f for f in self.catalogue.faqs if "code of conduct" in f.question.casefold()),
                None,
            )
            if not conduct and not faq:
                return self.result(
                    "No published code of conduct summary in this catalogue.",
                    status="not_found",
                )
            data = {
                "url": "https://agentengineering.world/code-of-conduct",
                "report_email": "conduct@super-agentic.ai",
                "summary": (conduct.text if conduct else faq.answer),
                "terms_url": "https://agentengineering.world/terms",
            }
            return self.result(
                "Code of conduct applies to attendees, speakers, partners, volunteers and organisers.",
                data,
                [conduct.id] if conduct else faq.source_ids,
            )
        if request.operation == "themes":
            rows = list(self.catalogue.themes)[: request.limit]
            source_ids = [s.id for s in self.catalogue.sources if s.kind == "theme"]
            return self.result(
                f"{len(rows)} program theme(s).",
                [t.model_dump(mode="json") for t in rows],
                source_ids,
                status="ok" if rows else "not_found",
            )
        if request.operation in {"about", "hq", "guide", "live", "bingo"}:
            from . import screens

            return getattr(screens, request.operation)(self, request)
        if request.operation in {"now", "next"}:
            from .screens import local_now

            event_id = self.default_live_event_id(request)
            if not event_id:
                return self.result(
                    "Choose an event_id with a published timed agenda.",
                    status="unavailable",
                )
            event = self.events[event_id]
            if event.cancelled:
                return self.result(
                    "This event is cancelled; no scheduled sessions are running.",
                    {"event_id": event_id, "session": None, "state": "cancelled"},
                    event.source_ids,
                    status="unavailable",
                )
            now = local_now(self, request, event.timezone)
            timed = [
                s for s in self.catalogue.sessions if s.event_id == event_id and s.start and s.end
            ]
            timed.sort(key=lambda s: s.start)
            current = next((s for s in timed if s.start <= now < s.end), None)
            upcoming = next((s for s in timed if s.start > now), None)
            if self.state(event) == "past":
                return self.past_live_answer(request, event, now, current)
            if request.operation == "now":
                if current:
                    return self.result(
                        f"Now: {current.title}.",
                        {
                            "event_id": event_id,
                            "as_of": now.isoformat(),
                            "session": self.talk_payload(current),
                        },
                        current.source_ids,
                    )
                return self.result(
                    "Nothing is on right now in the published agenda.",
                    {
                        "event_id": event_id,
                        "as_of": now.isoformat(),
                        "session": None,
                        "next": self.talk_payload(upcoming) if upcoming else None,
                    },
                    event.source_ids,
                    status="not_found",
                )
            if upcoming:
                return self.result(
                    f"Next: {upcoming.title}.",
                    {
                        "event_id": event_id,
                        "as_of": now.isoformat(),
                        "session": self.talk_payload(upcoming),
                    },
                    upcoming.source_ids,
                )
            return self.result(
                "No later sessions remain in the published agenda.",
                {"event_id": event_id, "as_of": now.isoformat(), "session": None},
                event.source_ids,
                status="not_found",
            )
        if request.operation == "agenda":
            rows = [s for s in self.catalogue.sessions if s.event_id in ids]
            if request.session_id:
                rows = [s for s in rows if s.id == request.session_id]
            wanted = terms(request.topic or "")
            if wanted:
                rows = [
                    s
                    for s in rows
                    if wanted
                    & terms(
                        s.title
                        + " "
                        + " ".join(s.topics)
                        + " "
                        + " ".join(self.sources[i].text for i in s.source_ids)
                    )
                ]
            rows = rows[: request.limit]
            artifact = None
            lone = self.events.get(request.event_id or "")
            if not rows and lone and lone.programme_note and not lone.talks_announced:
                return self.result(
                    f"{lone.title}: {lone.programme_note} Details: {lone.page_url}",
                    {
                        "event_id": lone.id,
                        "state": self.state(lone),
                        "programme_note": lone.programme_note,
                        "talks_announced": False,
                        "page_url": str(lone.page_url) if lone.page_url else None,
                    },
                    lone.source_ids,
                )
            if request.format == "ics":
                event = self.events[request.event_id]
                timed = [s for s in rows if s.start and s.end]
                if not timed:
                    return self.result(
                        "No selected sessions have published start and end times; calendar export unavailable.",
                        status="unavailable",
                    )
                artifact = calendar(event, timed, self.clock())
            agenda_event = self.events.get(request.event_id or "") or (
                events[0] if len(events) == 1 else None
            )
            return self.result(
                f"{len(rows)} agenda entry/entries matched. This is the published agenda"
                + (
                    f" from {long_date(agenda_event.date)}."
                    if agenda_event and self.state(agenda_event) == "past"
                    else ". The event is fully booked; see the day guide for arriving and getting here."
                    if agenda_event and agenda_event.registration_status == "fully_booked"
                    else "; attendance is subject to registration."
                ),
                [s.model_dump(mode="json") for s in rows],
                [i for s in rows for i in s.source_ids],
                artifact=artifact,
                status="ok" if rows else "not_found",
            )
        if request.operation == "tickets":
            if not events:
                return self.result("No event matches the filters.", status="not_found")
            event = events[0]
            now = self.clock()
            current = [
                o.model_dump(mode="json")
                for o in event.offers
                if o.valid_from <= now
                and (o.valid_until is None or now < o.valid_until)
                and not o.sold_out
                and self.state(event) not in {"past", "cancelled"}
            ]
            if event.registration_status == "coming_soon":
                note = event.registration_note or "Registration opening soon."
                page = str(event.page_url) if event.page_url else "https://agentengineering.world"
                return self.result(
                    f"{event.title}: {note} Watch {page} for updates.",
                    {
                        "event_id": event.id,
                        "registration_status": "coming_soon",
                        "registration_note": note,
                        "current_offers": [],
                        "published_offers": [],
                        "page_url": page,
                        "state": self.state(event),
                        "live_availability_verified": False,
                    },
                    event.source_ids,
                )
            if event.registration_status == "fully_booked":
                guide = self.catalogue.guide
                past = self.state(event) == "past"
                guide_url = (
                    str(guide.url) if guide and guide.event_id == event.id and not past else None
                )
                note = PAST_FULLY_BOOKED if past else event.registration_note or "Fully booked."
                return self.result(
                    f"{event.title}: {note}" + (f" Day guide: {guide_url}" if guide_url else ""),
                    {
                        "event_id": event.id,
                        "registration_status": "fully_booked",
                        "registration_note": note,
                        "current_offers": [],
                        "published_offers": [],
                        "state": self.state(event),
                        "day_guide_url": guide_url,
                        "live_availability_verified": False,
                    },
                    [
                        i
                        for i in [*event.source_ids, *([] if past else ["guide-seating"])]
                        if i in self.sources
                        and self.sources[i].kind
                        not in ({"tickets", "guide"} if past else {"tickets"})
                    ],
                )
            intro = ""
            if event.registration_status == "open" and event.registration_note:
                intro = f"{event.title}: {event.registration_note}" + (
                    f" Register at {event.registration_url}." if event.registration_url else ""
                )
                if event.offers:
                    symbol = {"GBP": "£", "USD": "$", "EUR": "€"}
                    tiers = ", ".join(
                        f"{o.name} {symbol.get(o.currency, o.currency + ' ')}{o.amount}"
                        for o in event.offers
                    )
                    intro += f" Published tiers: {tiers}."
                intro += " "
            return self.result(
                intro
                + "Published price window only. Availability and approval must be confirmed on the registration page.",
                {
                    "event_id": event.id,
                    "registration_status": event.registration_status or "open",
                    "current_offers": current,
                    "published_offers": [o.model_dump(mode="json") for o in event.offers],
                    "registration_url": str(event.registration_url)
                    if event.registration_url
                    else None,
                    "state": self.state(event),
                    "live_availability_verified": False,
                },
                event.source_ids,
            )
        if request.operation == "recordings":
            rows = [
                {
                    "event_id": e.id,
                    "title": e.title,
                    "url": str(e.recording_url),
                    "source_ids": list(e.source_ids),
                }
                for e in events
                if e.recording_url
            ]
            seen = {r["url"] for r in rows}
            for talk in self.catalogue.talks:
                url = (
                    f"https://www.youtube.com/watch?v={talk.youtube_id}"
                    if talk.youtube_id
                    else None
                )
                video = {
                    str(u) for e in events if e.id == talk.event_id for u in [e.recording_url] if u
                }
                if talk.kind == "a2a" or not url or talk.event_id not in ids or video & {url}:
                    continue
                if any(talk.youtube_id in u for u in seen | video):
                    continue
                seen.add(url)
                rows.append(
                    {
                        "event_id": talk.event_id,
                        "title": talk.title,
                        "url": url,
                        "slug": talk.slug,
                        "kind": talk.kind,
                        **({"summary": talk.summary} if talk.summary else {}),
                        "talk_url": str(talk.url),
                        "source_ids": list(talk.source_ids),
                    }
                )
            links = self.catalogue.site_links
            if links and LONDON_ID in ids and "london-videos" in self.sources:
                rows.insert(
                    0,
                    {
                        "event_id": LONDON_ID,
                        "title": "AgentEng London 2026 recordings",
                        "url": str(links.london_videos),
                        "kind": "page",
                        "source_ids": ["london-videos"],
                    },
                )
            rows = rows[: request.limit]
            answer = f"{len(rows)} published recording link(s)."
            pending = [
                t
                for t in self.catalogue.talks
                if t.status == "recording-coming-soon" and t.event_id in ids and t.gallery
            ]
            recorded_talks = [
                t
                for t in self.catalogue.talks
                if t.status == "recorded" and t.kind == "talk" and t.event_id in ids and t.gallery
            ]
            if pending:
                if recorded_talks:
                    answer += (
                        " Some AgentEng London 2026 talk recordings are still coming soon:"
                        " run agenteng gallery --city London."
                    )
                else:
                    answer += (
                        " The AgentEng London 2026 welcome video is out and the talk recordings"
                        " are coming soon: run agenteng gallery --city London."
                    )
            return self.result(
                answer,
                rows,
                [s for r in rows for s in r["source_ids"]],
                status="ok" if rows else "not_found",
            )
        # Search/ask returns literal, attributed excerpts. It never paraphrases with a model.
        wanted = terms(request.query)
        a2a_wanted = bool(A2A_TALKS_QUESTION.search(request.query))
        candidates = [
            s
            for s in self.catalogue.sources
            if s.id not in self.retired_sources
            and (s.kind != "a2a-talks" or a2a_wanted)
            and (
                s.event_id in ids
                or (not request.event_id and not request.city and s.event_id is None)
            )
        ]
        scored = sorted(
            [(len(wanted & terms(s.text)), s) for s in candidates],
            key=lambda item: (-item[0], item[1].id),
        )
        rows = [s for score, s in scored if score > 0][: request.limit]
        answer = (
            "Published source excerpts matched your query."
            if rows
            else "No published sources matched. Try events, agenda, guide or a more specific query."
        )
        return self.result(
            answer,
            [{"source_id": s.id, "excerpt": s.text, "url": str(s.url)} for s in rows],
            [s.id for s in rows],
            status="ok" if rows else "not_found",
        )

    async def execute(self, request: Request, *, token: str | None = None) -> Result:
        if request.operation == "chat":
            from .public_chat import PublicChat

            if self._chat_runtime is None:
                self._chat_runtime = PublicChat(self)
            return await self._chat_runtime.execute(request)
        if request.engine in {"lookup", "auto"}:
            # auto deliberately stays model-free in this release.
            return self.lookup(request)
        enabled = (
            self.settings.enable_rlm if request.engine == "rlm" else self.settings.enable_standard
        )
        if not enabled:
            return self.result(
                f"{request.engine} engine is disabled by the operator.", status="unavailable"
            )
        if not self.authorized(token):
            return self.result(
                "Optional model engines require the operator credential.", status="unavailable"
            )
        if not self.provider and not (self.settings.model and self.settings.model_api_key):
            return self.result("Optional model provider is not configured.", status="unavailable")
        evidence = self.lookup(request.model_copy(update={"engine": "lookup"}))
        if not evidence.sources:
            return evidence
        if not self._model_slot.acquire(blocking=False):
            return self.result(
                "Optional inference is busy; retry later or use lookup.", status="unavailable"
            )
        cancelled = threading.Event()

        def run():
            # Lock remains held if the client cancels while a provider call is in flight.
            try:
                from .engines import run_engine

                return run_engine(
                    request,
                    evidence.sources,
                    self.settings,
                    self.provider,
                    cancelled,
                    snapshot={
                        "evaluated_at": evidence.evaluated_at.isoformat(),
                        "published_at": evidence.published_at.isoformat(),
                        "stale": evidence.stale,
                    },
                )
            finally:
                self._model_slot.release()

        try:
            future = asyncio.get_running_loop().run_in_executor(None, run)
            # Shield the queued worker too: cancellation must not strand its acquired slot.
            future.add_done_callback(lambda f: f.exception() if not f.cancelled() else None)
            output = await asyncio.wait_for(asyncio.shield(future), self.settings.request_timeout)
            return self.result(
                output["answer"],
                source_ids=output["source_ids"],
                engine=request.engine,
                usage=output["usage"],
            )
        except asyncio.CancelledError:
            cancelled.set()
            raise
        except Exception:
            cancelled.set()
            # Do not leak provider errors/credentials or catalogue-independent model content.
            return self.result(
                "Optional inference failed or exhausted its limits. Use lookup for published facts.",
                status="unavailable",
                engine=request.engine,
            )
