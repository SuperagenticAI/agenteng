"""Decision Engineering: System 1, System 2 and a confidence router.

Static, deterministic content and one pure function. No model calls, no network, no
storage. The same answers come back from the CLI, REST, MCP and A2A.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import Request, Result
    from .service import Service

DECISION_SECTIONS = ("system1", "system2", "route")
DEFAULT_THRESHOLD = 0.8

DESCRIPTION = (
    "Designing how an agent decides: which calls take a fast, cached path, which take a "
    "slow, deliberate path, and the explicit rule that routes between them, with every "
    "consequential decision logged."
)

SYSTEM1 = {
    "id": "system1",
    "title": "System 1: fast, intuitive",
    "summary": "Cached policy, low latency. For routine, low risk calls.",
    "how": [
        "Answer from a cached policy, a lookup table, a rule or a single cheap call.",
        "No planning step and no second opinion.",
        "Log the input, the policy used and the output.",
    ],
    "use_when": [
        "The call is routine and has been seen many times.",
        "Being wrong is cheap and easy to undo.",
        "Confidence is at or above the threshold.",
    ],
    "risks": [
        "Stale policy: the world changed but the cache did not.",
        "Overconfidence: a high score on an unfamiliar input.",
    ],
}

SYSTEM2 = {
    "id": "system2",
    "title": "System 2: slow, deliberate",
    "summary": "Plan, verify, commit. For high stakes calls.",
    "how": [
        "Plan: write down the options, the evidence and what would change the decision.",
        "Verify: check the plan with deterministic checks, a second reviewer or a human.",
        "Commit: act, record who or what decided and how to roll back.",
    ],
    "steps": ["plan", "verify", "commit"],
    "use_when": [
        "The call is high stakes, irreversible or affects other people.",
        "The input is unfamiliar or confidence is below the threshold.",
        "A policy or regulation requires a recorded justification.",
    ],
    "risks": [
        "Latency and cost: deliberate paths are slower and more expensive.",
        "Rubber stamping: a verify step that never says no is not verification.",
    ],
}

REFERENCES = [
    {
        "id": "dual-process-theory",
        "title": "Dual process theory (System 1 and System 2)",
        "url": "https://en.wikipedia.org/wiki/Dual_process_theory",
        "used_for": "The fast and slow modes these commands name.",
    },
]

COMMANDS = [
    {"command": "agenteng decision system1", "summary": "The fast, cached decision mode."},
    {"command": "agenteng decision system2", "summary": "The slow, deliberate decision mode."},
    {
        "command": "agenteng decision route [--confidence X] [--threshold T] [--stakes high]",
        "summary": "The confidence router; with --confidence it routes one call.",
    },
    {"command": "agenteng learn decision", "summary": "Decision Engineering primitives."},
]

NOTES = [
    "Deterministic guidance; agenteng makes no model calls for these commands.",
    "The 0.8 threshold is an example default. Set yours from measured calibration.",
]


def route(confidence: float | None, threshold: float | None, stakes: str | None) -> dict:
    """Pure routing rule: high stakes or confidence below the threshold go to System 2."""
    cutoff = DEFAULT_THRESHOLD if threshold is None else threshold
    rule = {
        "threshold": cutoff,
        "rules": [
            "stakes high -> system2",
            f"confidence >= {cutoff} -> system1",
            f"confidence < {cutoff} -> system2",
        ],
    }
    if confidence is None:
        return {**rule, "decision": None}
    if stakes == "high":
        mode, reason = "system2", "stakes are high, so the deliberate path is required"
    elif confidence >= cutoff:
        mode, reason = "system1", f"confidence {confidence} >= {cutoff}"
    else:
        mode, reason = "system2", f"confidence {confidence} < {cutoff}"
    return {
        **rule,
        "decision": {
            "confidence": confidence,
            "stakes": stakes or "low",
            "mode": mode,
            "reason": reason,
        },
    }


def lookup(service: Service, request: Request) -> Result:
    section = request.section
    base = {"commands": COMMANDS, "references": REFERENCES, "notes": NOTES}
    if section == "system1":
        return service.result(
            f"{SYSTEM1['title']}. {SYSTEM1['summary']}", {"mode": SYSTEM1, **base}
        )
    if section == "system2":
        return service.result(
            f"{SYSTEM2['title']}. {SYSTEM2['summary']} Steps: plan -> verify -> commit.",
            {"mode": SYSTEM2, **base},
        )
    if section == "route":
        data = route(request.confidence, request.threshold, request.stakes)
        cutoff = data["threshold"]
        if data["decision"] is None:
            answer = (
                f"Decision model: route by confidence. Confidence >= {cutoff} -> system 1; "
                f"confidence < {cutoff} -> system 2; high stakes -> system 2. "
                "Pass --confidence to route one call."
            )
        else:
            decision = data["decision"]
            answer = f"Route to {decision['mode']}: {decision['reason']}."
        return service.result(answer, {"model": "confidence-threshold", **data, **base})
    return service.result(
        f"Decision Engineering: {DESCRIPTION} Commands: agenteng decision system1, "
        "agenteng decision system2, agenteng decision route.",
        {
            "discipline": {
                "id": "decision",
                "title": "Decision Engineering",
                "description": DESCRIPTION,
            },
            "modes": [SYSTEM1, SYSTEM2],
            "router": route(None, None, None),
            **base,
        },
    )
