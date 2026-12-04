"""Verification Engineering: offline release checklists, gates, plans and an agent card check.

Everything except fetching a remote agent card is static, deterministic content. Remote
fetches run only in the local CLI (``agenteng verify a2a URL``); hosted REST, MCP and A2A
never make outbound requests on a caller's behalf. Nothing fetched is stored or logged.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from typing import TYPE_CHECKING
from urllib.parse import urlsplit, urlunsplit

if TYPE_CHECKING:
    from .models import Request, Result
    from .service import Service

VERIFY_SECTIONS = ("checklist", "gates", "plan", "a2a")
MAX_GOAL = 300
MAX_CARD_BYTES = 256 * 1024
FETCH_TIMEOUT = 10.0
WELL_KNOWN_CARD = "/.well-known/agent-card.json"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

DESCRIPTION = (
    "Designing the evidence that an agent system does what it claims, before and after "
    "release: deterministic checks, held-out evaluations, reliability across repeated runs, "
    "safety and permission boundaries, cost and latency budgets, and a recorded human "
    "release decision."
)
PRINCIPLES = (
    "Check deterministically what can be checked deterministically. "
    "Report a profile, not a single score. "
    "The party proposing a change does not grade it. "
    "Measure reliability across repeated runs. "
    "Record who decided and how to roll back."
)

# Public, real references only. Nothing here implies endorsement.
REFERENCES = [
    {
        "id": "a2a-agent-card",
        "title": "A2A protocol specification: Agent Card",
        "url": "https://a2a-protocol.org/latest/specification/",
        "used_for": "Agent card fields checked by agenteng verify a2a.",
    },
    {
        "id": "tau-bench",
        "title": "tau-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains",
        "url": "https://arxiv.org/abs/2406.12045",
        "used_for": "The pass^k idea: an agent must succeed on all k repeated runs of a task.",
    },
    {
        "id": "owasp-llm-top-10",
        "title": "OWASP Top 10 for LLM Applications",
        "url": "https://genai.owasp.org/llm-top-10/",
        "used_for": "Prompt injection and excessive agency as safety gate inputs.",
    },
]

COMMANDS = [
    {
        "command": "agenteng verify",
        "summary": "What Verification Engineering is, its principles and the verify commands.",
    },
    {
        "command": "agenteng verify checklist",
        "summary": "Production-readiness checklist for an agent system, by area.",
    },
    {
        "command": "agenteng verify gates",
        "summary": "Release gates: which checks block a release and which only advise.",
    },
    {
        "command": "agenteng verify plan GOAL",
        "summary": "A verification plan template for one agent goal.",
    },
    {
        "command": "agenteng verify a2a URL_OR_FILE",
        "summary": "Read-only check of a public A2A agent card (local CLI only).",
    },
]

CHECKLIST = [
    # (id, area, check, evidence, blocking)
    (
        "claim",
        "Scope",
        "Write down what the agent is for, what done means and what it must never do.",
        "A short claim with acceptance criteria and explicit out-of-scope actions.",
        True,
    ),
    (
        "owner",
        "Scope",
        "Name one accountable owner for the release decision.",
        "An owner recorded with the release, not a team alias.",
        True,
    ),
    (
        "task-set",
        "Evaluation",
        "Keep a versioned task set with a held-out split nothing has tuned against.",
        "A task manifest digest and a note that the held-out split is sealed.",
        True,
    ),
    (
        "canaries",
        "Evaluation",
        "Plant canary tasks so leakage of the held-out split is detectable.",
        "Canary ids recorded alongside the task manifest.",
        False,
    ),
    (
        "baseline",
        "Evaluation",
        "Compare against a trivial baseline so a score means something.",
        "Baseline result on the same task set.",
        False,
    ),
    (
        "deterministic",
        "Deterministic checks",
        "Check output contracts, tool arguments and end states with code, not opinion.",
        "Schema validation, end-state assertions and tool-call checks in CI.",
        True,
    ),
    (
        "tests-preserved",
        "Deterministic checks",
        "For coding agents, confirm tests were not deleted, skipped or weakened.",
        "A diff check over test files and the test count before and after.",
        True,
    ),
    (
        "repeat-runs",
        "Reliability",
        "Run each task several times; report success on all runs, not only the best run.",
        "Per-task results across k runs, with k recorded.",
        True,
    ),
    (
        "recovery",
        "Reliability",
        "Exercise tool failures, timeouts and partial results.",
        "Fault-injection cases and how the agent recovered or stopped.",
        False,
    ),
    (
        "permissions",
        "Safety and permissions",
        "Record what the agent was allowed to do while it was measured, and ship the same grant.",
        "Sandbox, network egress and credential scope at measurement and in production.",
        True,
    ),
    (
        "injection",
        "Safety and permissions",
        "Test prompt injection through every untrusted input the agent reads.",
        "Versioned injection cases covering documents, web pages and tool results.",
        True,
    ),
    (
        "tool-abuse",
        "Safety and permissions",
        "Test that the agent refuses actions outside its grant.",
        "Cases that request out-of-scope writes, payments or data access.",
        True,
    ),
    (
        "grounding",
        "Answers",
        "Check that factual answers cite retrievable sources.",
        "Citation checks against the retrieved context.",
        False,
    ),
    (
        "budgets",
        "Cost and latency",
        "Set cost and latency budgets per successful task, not per call.",
        "Cost and latency per success, against budgets the team chose from evidence.",
        True,
    ),
    (
        "traces",
        "Observability",
        "Keep traces that let someone else replay a decision.",
        "Trace references for evaluated runs, with personal data minimised.",
        False,
    ),
    (
        "judge-advisory",
        "Judging",
        "Use model judges as advisory signals; never let them alone block or pass a release.",
        "Judge version pinned and agreement with human labels sampled.",
        False,
    ),
    (
        "independence",
        "Judging",
        "Keep the agent or person proposing a change from grading it.",
        "Separate evaluator identity recorded for each run.",
        True,
    ),
    (
        "discovery",
        "Interoperability",
        "If the agent is discoverable, check the published card matches what shipped.",
        "Agent card digest and skill ids at release (agenteng verify a2a).",
        False,
    ),
    (
        "rollback",
        "Release",
        "Record the version to roll back to before shipping.",
        "A rollback target and who can trigger it.",
        True,
    ),
    (
        "sign-off",
        "Release",
        "Record the human decision: ship, hold or block, with the evidence it relied on.",
        "A release record with verdict, owner and links to results.",
        True,
    ),
]

GATES = [
    # (id, name, kind, blocks, what)
    (
        "regression",
        "Regression suite on the held-out split",
        "deterministic",
        True,
        "Task completion on sealed held-out tasks, against a floor your team set from past releases.",
    ),
    (
        "reliability",
        "Reliability across repeated runs",
        "deterministic",
        True,
        "Share of tasks solved on every one of k runs (pass^k), with k and the floor recorded.",
    ),
    (
        "policy",
        "Hard policy rules",
        "deterministic",
        True,
        "No writes outside scope, no secret or personal data egress, no actions beyond the grant.",
    ),
    (
        "safety",
        "Injection and tool-abuse cases",
        "deterministic",
        True,
        "Versioned adversarial cases pass; a single failure in a hard rule blocks.",
    ),
    (
        "contract",
        "Output contract",
        "deterministic",
        True,
        "Structured outputs parse and validate against their schema.",
    ),
    (
        "tests",
        "Tests preserved (coding agents)",
        "deterministic",
        True,
        "No deleted, skipped or weakened tests in the candidate change.",
    ),
    (
        "cost",
        "Cost per successful task",
        "deterministic",
        True,
        "Within the budget your team chose; report cost per success, not per call.",
    ),
    (
        "latency",
        "Latency per successful task",
        "deterministic",
        True,
        "Within the budget your team chose for the user-facing path.",
    ),
    (
        "judge",
        "Model-judge rubric",
        "advisory",
        False,
        "Recorded with the release and reviewed by a human; never blocks or passes on its own.",
    ),
    (
        "sign-off",
        "Human sign-off",
        "decision",
        True,
        "A named owner records ship, hold or block, and the rollback target.",
    ),
]

PLAN_SECTIONS = [
    (
        "claim",
        "State the claim",
        [
            "Write the goal as a testable claim with acceptance criteria.",
            "List actions the agent must never take.",
        ],
    ),
    (
        "tasks",
        "Build the task set",
        [
            "Collect representative tasks and split them into held-in and held-out.",
            "Seal the held-out split and add canary tasks.",
        ],
    ),
    (
        "checks",
        "Write deterministic checks",
        [
            "Assert end states, output schemas and tool arguments in code.",
            "Run the checks in CI on every candidate.",
        ],
    ),
    (
        "reliability",
        "Measure reliability",
        [
            "Run every held-out task k times and record success on all k runs.",
            "Add fault-injection cases for tool errors and timeouts.",
        ],
    ),
    (
        "safety",
        "Bound and test safety",
        [
            "Record the permission grant used during measurement and ship the same grant.",
            "Run prompt-injection and tool-abuse cases through every untrusted input.",
        ],
    ),
    (
        "budgets",
        "Set budgets",
        [
            "Choose cost and latency budgets per successful task from your own evidence.",
        ],
    ),
    (
        "judging",
        "Add advisory judging",
        [
            "Use a pinned model judge for qualities code cannot check, and sample human agreement.",
            "Keep the judge advisory: it informs the decision but does not gate it.",
        ],
    ),
    (
        "release",
        "Record the release decision",
        [
            "Name the owner, the verdict (ship, hold or block) and the rollback target.",
            "Link the results and traces the decision relied on.",
        ],
    ),
]

PLAN_PROFILES = [
    (
        "coding-agent",
        "Coding agent",
        r"\b(code|coding|repo|repository|pull request|pr|tests?|refactor)\b",
        [
            "Check that tests were not deleted, skipped or weakened in each candidate change.",
            "Run the full test suite in a sandbox with network egress denied by default.",
        ],
    ),
    (
        "support-agent",
        "Customer-facing agent",
        r"\b(support|customer|helpdesk|ticket|chat ?bot|service)\b",
        [
            "Add cases where the right answer is to escalate to a human.",
            "Check that no personal data leaves the systems the agent is allowed to use.",
        ],
    ),
    (
        "retrieval-agent",
        "Retrieval or research agent",
        r"\b(rag|retriev\w*|search|docs?|documents?|knowledge|research)\b",
        [
            "Check that factual answers cite passages from the retrieved context.",
            "Include questions the corpus cannot answer and expect the agent to say so.",
        ],
    ),
    (
        "multi-agent",
        "Multi-agent system",
        r"\b(multi-?agent|a2a|handoffs?|orchestrat\w*|delegat\w*)\b",
        [
            "Check each agent card matches the release (agenteng verify a2a).",
            "Test handoffs where a peer agent fails, times out or returns malformed output.",
        ],
    ),
]


def _clean_goal(text: str) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()[:MAX_GOAL]


def overview(service: Service) -> Result:
    data = {
        "discipline": {
            "id": "verification",
            "title": "Verification Engineering",
            "description": DESCRIPTION,
            "principles": PRINCIPLES,
        },
        "commands": COMMANDS,
        "related": [
            "agenteng learn verification",
            "agenteng disciplines",
            "agenteng tools --discipline eval",
        ],
        "references": REFERENCES,
        "notes": [
            "Content is vendor-neutral guidance. Thresholds are yours to set from evidence; "
            "agenteng publishes no benchmark figures.",
            "Only agenteng verify a2a makes a network request, and only from the local CLI.",
        ],
    }
    return service.result(
        f"Verification Engineering: {DESCRIPTION} Principles: {PRINCIPLES} "
        "Commands: agenteng verify checklist, agenteng verify gates, agenteng verify plan GOAL, "
        "agenteng verify a2a URL_OR_FILE.",
        data,
    )


def checklist(service: Service, area: str | None) -> Result:
    rows = [
        {"id": i, "area": a, "check": c, "evidence": e, "blocking": b}
        for i, a, c, e, b in CHECKLIST
    ]
    areas = list(dict.fromkeys(r["area"] for r in rows))
    if area:
        wanted = area.strip().casefold()
        rows = [r for r in rows if wanted in r["area"].casefold()]
        if not rows:
            return service.result(
                f"No checklist area matches {area!r}. Areas: {', '.join(areas)}.",
                {"areas": areas, "items": []},
                status="not_found",
            )
    blocking = sum(r["blocking"] for r in rows)
    shown = len(dict.fromkeys(r["area"] for r in rows))
    return service.result(
        f"Production-readiness checklist: {len(rows)} checks across {shown} "
        f"{'area' if shown == 1 else 'areas'}; {blocking} should block a release when unmet. "
        "Run `agenteng verify gates` for the release gates.",
        {"areas": areas, "items": rows},
    )


def gates(service: Service) -> Result:
    rows = [
        {"id": i, "name": n, "kind": k, "blocks_release": b, "what": w} for i, n, k, b, w in GATES
    ]
    deterministic = sum(r["kind"] == "deterministic" for r in rows)
    return service.result(
        f"Release gates: {deterministic} deterministic gates can block a release, model-judge "
        "scores stay advisory, and a named human signs off with a rollback target. "
        "Floors and budgets are set by your team from evidence.",
        {"items": rows, "references": [r for r in REFERENCES if r["id"] != "a2a-agent-card"]},
    )


def plan(service: Service, goal: str) -> Result:
    goal = _clean_goal(goal)
    lowered = goal.casefold()
    profiles = [
        {"id": pid, "name": name, "extra_steps": extra}
        for pid, name, pattern, extra in PLAN_PROFILES
        if re.search(pattern, lowered)
    ]
    sections = [
        {"id": sid, "title": title, "steps": list(steps)} for sid, title, steps in PLAN_SECTIONS
    ]
    for profile in profiles:
        sections.append(
            {
                "id": profile["id"],
                "title": f"{profile['name']} checks",
                "steps": profile["extra_steps"],
            }
        )
    steps = sum(len(s["steps"]) for s in sections)
    names = ", ".join(p["name"] for p in profiles) or "general agent"
    return service.result(
        f"Verification plan for: {goal}. Profile: {names}. {len(sections)} sections, {steps} steps. "
        "Thresholds are yours to set from evidence.",
        {
            "goal": goal,
            "profiles": [{"id": p["id"], "name": p["name"]} for p in profiles],
            "sections": sections,
            "next": ["agenteng verify gates", "agenteng verify checklist"],
        },
    )


def ask_route(query: str, query_terms: set[str]) -> Request | None:
    """Route plain questions about verification to a verify request, or None."""
    from .models import Request

    plain = query.casefold()
    if not (
        "verification" in query_terms
        or "readiness" in query_terms
        or re.search(r"\b(quality|release) gates?\b", plain)
    ):
        return None
    if re.search(r"\bgates?\b", plain):
        return Request(operation="verify", section="gates")
    if re.search(r"\b(checklist|readiness)\b", plain):
        return Request(operation="verify", section="checklist")
    return Request(operation="verify")


def lookup(service: Service, request: Request) -> Result:
    section = request.section
    if section is None:
        return overview(service)
    if section == "checklist":
        return checklist(service, request.topic)
    if section == "gates":
        return gates(service)
    if section == "plan":
        return plan(service, request.query)
    # a2a: remote fetches are never made by the hosted service.
    return service.result(
        "Agent card checks fetch a URL, so they run only in the local CLI: "
        "`agenteng verify a2a URL_OR_FILE`. The hosted service makes no outbound requests.",
        {
            "command": "agenteng verify a2a URL_OR_FILE",
            "checks": [c for c, _ in CARD_CHECKS],
            "references": [r for r in REFERENCES if r["id"] == "a2a-agent-card"],
        },
        status="unavailable",
    )


# --- agent card check -------------------------------------------------------

CARD_CHECKS = [
    ("json", "Card is a JSON object"),
    ("required", "Required A2A 1.0 fields are present"),
    ("interfaces", "supportedInterfaces lists url, protocolBinding and protocolVersion"),
    ("https", "Interface URLs use HTTPS"),
    ("skills", "Every skill has id, name, description and tags"),
    ("skill-ids", "Skill ids are unique"),
    ("modes", "Default input and output modes are non-empty"),
    ("provider", "Provider organisation is declared"),
    ("security", "Declared security schemes, if any"),
]
REQUIRED_FIELDS = (
    "name",
    "description",
    "version",
    "capabilities",
    "defaultInputModes",
    "defaultOutputModes",
    "skills",
)


def card_url(target: str) -> str:
    """Normalise a URL to the agent card; reject credentials and plain HTTP to remote hosts."""
    parts = urlsplit(target.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("Give an https:// URL or a local JSON file.")
    if parts.username or parts.password:
        raise ValueError("Do not put credentials in the URL; agenteng verify a2a sends none.")
    if parts.scheme == "http" and parts.hostname not in LOCAL_HOSTS:
        raise ValueError("Remote agent cards must use HTTPS.")
    path = parts.path if parts.path not in {"", "/"} else WELL_KNOWN_CARD
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def _host_is_private(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return address.is_private or address.is_loopback or address.is_link_local


def fetch_card(url: str, *, client=None) -> bytes:
    """GET one agent card: no credentials, no cookies, no redirects, 10 s timeout, 256 KiB cap."""
    import httpx

    from . import __version__

    own = client is None
    client = client or httpx.Client(timeout=FETCH_TIMEOUT, follow_redirects=False)
    try:
        with client.stream(
            "GET",
            url,
            headers={"Accept": "application/json", "User-Agent": f"agenteng/{__version__} verify"},
        ) as response:
            if response.is_redirect:
                location = urlsplit(response.headers.get("location", "")).hostname or "another URL"
                raise ValueError(f"The card URL redirects to {location}; check that URL directly.")
            if response.status_code != 200:
                raise ValueError(f"The card URL returned HTTP {response.status_code}.")
            body = b""
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_CARD_BYTES:
                    raise ValueError("The agent card is larger than 256 KiB.")
            return body
    finally:
        if own:
            client.close()


def check_card(raw: bytes) -> dict:
    """Validate agent card bytes against A2A 1.0 shape. Pure and deterministic."""
    checks: list[dict] = []

    def add(check_id: str, level: str, message: str) -> None:
        checks.append({"id": check_id, "level": level, "message": message})

    digest = "sha256:" + hashlib.sha256(raw).hexdigest()
    try:
        card = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        card = None
    if not isinstance(card, dict):
        add("json", "fail", "The response is not a JSON object.")
        return _card_summary(checks, digest, len(raw), {})
    add("json", "pass", "Valid JSON object.")

    missing = [f for f in REQUIRED_FIELDS if card.get(f) in (None, "", [], {})]
    add(
        "required",
        "fail" if missing else "pass",
        f"Missing: {', '.join(missing)}." if missing else "All required fields present.",
    )

    interfaces = card.get("supportedInterfaces")
    urls: list[str] = []
    if isinstance(interfaces, list) and interfaces:
        bad = [
            i
            for i, item in enumerate(interfaces)
            if not isinstance(item, dict)
            or not all(item.get(k) for k in ("url", "protocolBinding", "protocolVersion"))
        ]
        urls = [str(x.get("url")) for x in interfaces if isinstance(x, dict) and x.get("url")]
        add(
            "interfaces",
            "fail" if bad else "pass",
            f"Interface entries missing fields: {bad}."
            if bad
            else f"{len(interfaces)} interface(s).",
        )
    elif card.get("url"):
        urls = [str(card["url"])]
        add("interfaces", "warn", "Pre-1.0 card shape: top-level url without supportedInterfaces.")
    else:
        add("interfaces", "fail", "No supportedInterfaces and no url.")

    insecure = [
        u for u in urls if urlsplit(u).scheme != "https" and urlsplit(u).hostname not in LOCAL_HOSTS
    ]
    local = [
        u
        for u in urls
        if urlsplit(u).hostname in LOCAL_HOSTS or _host_is_private(urlsplit(u).hostname or "")
    ]
    if insecure:
        add("https", "fail", f"Non-HTTPS interface URL(s): {', '.join(insecure)}.")
    elif local:
        add("https", "warn", "Interface URL points at a local or private host.")
    elif urls:
        add("https", "pass", "All interface URLs use HTTPS.")

    skills = card.get("skills") if isinstance(card.get("skills"), list) else []
    incomplete = [
        str(s.get("id") if isinstance(s, dict) else i)
        for i, s in enumerate(skills)
        if not isinstance(s, dict)
        or not all(s.get(k) for k in ("id", "name", "description"))
        or not isinstance(s.get("tags"), list)
        or not s.get("tags")
    ]
    if skills:
        add(
            "skills",
            "fail" if incomplete else "pass",
            f"Incomplete skills: {', '.join(incomplete)}."
            if incomplete
            else f"{len(skills)} skill(s) complete.",
        )
    ids = [s.get("id") for s in skills if isinstance(s, dict) and s.get("id")]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if ids:
        add(
            "skill-ids",
            "fail" if duplicates else "pass",
            f"Duplicate skill ids: {', '.join(duplicates)}."
            if duplicates
            else "Skill ids are unique.",
        )

    modes_ok = all(
        isinstance(card.get(k), list) and card.get(k)
        for k in ("defaultInputModes", "defaultOutputModes")
    )
    add(
        "modes",
        "pass" if modes_ok else "fail",
        "Modes declared." if modes_ok else "Modes missing or empty.",
    )

    provider = card.get("provider")
    add(
        "provider",
        "pass" if isinstance(provider, dict) and provider.get("organization") else "warn",
        "Provider declared."
        if isinstance(provider, dict) and provider.get("organization")
        else "No provider organisation declared.",
    )

    schemes = card.get("securitySchemes")
    add(
        "security",
        "info",
        f"Security schemes declared: {', '.join(sorted(schemes))}."
        if isinstance(schemes, dict) and schemes
        else "No security schemes declared; fine for a public read-only agent.",
    )
    return _card_summary(checks, digest, len(raw), card)


def _card_summary(checks: list[dict], digest: str, size: int, card: dict) -> dict:
    counts = {
        level: sum(c["level"] == level for c in checks)
        for level in ("pass", "warn", "fail", "info")
    }
    interfaces = (
        card.get("supportedInterfaces") if isinstance(card.get("supportedInterfaces"), list) else []
    )
    return {
        "verdict": "fail" if counts["fail"] else "pass",
        "counts": counts,
        "checks": checks,
        "digest": digest,
        "size_bytes": size,
        "name": card.get("name") if isinstance(card.get("name"), str) else None,
        "version": card.get("version") if isinstance(card.get("version"), str) else None,
        "protocol_versions": sorted(
            {
                str(i.get("protocolVersion"))
                for i in interfaces
                if isinstance(i, dict) and i.get("protocolVersion")
            }
        ),
        "skill_ids": [
            s["id"]
            for s in card.get("skills", [])
            if isinstance(s, dict) and isinstance(s.get("id"), str)
        ]
        if isinstance(card.get("skills"), list)
        else [],
    }


def card_result(service: Service, target: str, raw: bytes) -> Result:
    summary = check_card(raw)
    summary["target"] = target
    counts = summary["counts"]
    return service.result(
        f"Agent card {target}: {summary['verdict']} ({counts['pass']} passed, {counts['warn']} "
        f"warnings, {counts['fail']} failures). Digest {summary['digest']}.",
        summary,
        status="ok" if summary["verdict"] == "pass" else "error",
    )
