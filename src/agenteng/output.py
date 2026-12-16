"""CLI output mode helpers and Agent Engineering palette."""

from __future__ import annotations

import io
import os
import sys

from rich.console import Console
from rich.theme import Theme

BLUE = "#357bff"
VIOLET = "#8c1aff"
MAGENTA = "#e020b8"

THEME = Theme(
    {
        "ae.blue": BLUE,
        "ae.violet": VIOLET,
        "ae.magenta": MAGENTA,
        "ae.title": f"bold {BLUE}",
        "ae.accent": VIOLET,
        "ae.meta": "dim",
        "ae.ok": "bold green",
        "ae.warn": "bold yellow",
        "ae.err": "bold red",
        "ae.sold": "bold red",
        "ae.price": f"bold {MAGENTA}",
    }
)


def display_text(value: str | None) -> str:
    """Human-facing text: replace em dashes without changing source data."""
    if not value:
        return ""
    return value.replace("\u2014", " - ").replace("\u2013", "-")


def stdout_is_tty() -> bool:
    return sys.stdout.isatty()


def stdin_is_tty() -> bool:
    return sys.stdin.isatty()


# Variables AI coding agents set in the shells they run. AI_AGENT is the proposed
# cross-vendor standard (@vercel/detect-agent); the rest are set by the named tools.
AGENT_ENV_VARS = (
    "AI_AGENT",
    "CLAUDECODE",
    "CURSOR_AGENT",
    "GEMINI_CLI",
    "CODEX_SANDBOX",
    "OPENCODE",
    "COPILOT_CLI",
    "ANTIGRAVITY_AGENT",
)
FALSY = {"", "0", "false", "no", "off"}


def output_mode() -> str:
    """AGENTENG_OUTPUT: "json", "text" or "" (automatic)."""
    value = os.environ.get("AGENTENG_OUTPUT", "").strip().lower()
    return value if value in {"json", "text"} else ""


def detected_agent() -> str | None:
    """The agent environment variable that is set, or None. AGENTENG_AGENT=0 opts out."""
    if os.environ.get("AGENTENG_AGENT", "").strip().lower() in FALSY - {""}:
        return None
    if os.environ.get("AGENTENG_AGENT", "").strip().lower() not in FALSY:
        return "AGENTENG_AGENT"
    for name in AGENT_ENV_VARS:
        if os.environ.get(name, "").strip().lower() not in FALSY:
            return name
    return None


def explicit_json(ctx) -> bool:
    """JSON was asked for: --json, AGENTENG_OUTPUT=json, or a detected AI agent shell."""
    if ctx is not None and (ctx.obj or {}).get("as_json"):
        return True
    mode = output_mode()
    if mode:
        return mode == "json"
    return detected_agent() is not None


def use_json(ctx) -> bool:
    """JSON for agents: --json, AGENTENG_OUTPUT=json, an agent shell, or non-TTY stdout.

    AGENTENG_OUTPUT=text keeps human output even in an agent shell (a TTY is still needed).
    """
    if ctx is not None and (ctx.obj or {}).get("as_json"):
        return True
    mode = output_mode()
    if mode == "json":
        return True
    if mode != "text" and detected_agent() is not None:
        return True
    return not stdout_is_tty()


def interactive_allowed(ctx=None) -> bool:
    """Menus and pickers only for a person at a terminal, never for agents or --json."""
    if os.environ.get("AGENTENG_NO_INPUT", "").strip().lower() not in FALSY:
        return False
    if ctx is not None and (ctx.obj or {}).get("no_input"):
        return False
    if explicit_json(ctx):
        return False
    return stdout_is_tty() and stdin_is_tty()


def make_console(*, record: bool = False, width: int | None = None) -> Console:
    # soft_wrap must stay False: True crops long Panel lines instead of wrapping.
    kwargs: dict = {"theme": THEME, "highlight": False, "soft_wrap": False}
    if record:
        # Record into an isolated buffer. Set width and height together so Rich
        # does not treat a dumb TERM (common in CI) as a fixed 80x25 console.
        kwargs["record"] = True
        kwargs["force_terminal"] = True
        kwargs["width"] = width or 88
        kwargs["height"] = 10_000
        kwargs["file"] = io.StringIO()
    elif width is not None:
        kwargs["width"] = width
    return Console(**kwargs)


# List and snapshot operations where "nothing matched" is a valid answer, not a failure.
EMPTY_OK_OPERATIONS = frozenset(
    {
        "events",
        "speakers",
        "talks",
        "faq",
        "themes",
        "sponsors",
        "recordings",
        "a2a-talks",
        "gallery",
        "search",
        "ask",
        "agenda",
        "now",
        "next",
        "live",
    }
)


def empty_but_valid(result, operation: str) -> bool:
    """True for an empty list or "nothing on now" snapshot, so the CLI exits 0.

    The Result JSON is unchanged (status stays ``not_found``) for MCP, A2A and HTTP.
    Unknown IDs return empty ``data`` (``{}``) and still exit 1.
    """
    if result.status != "not_found" or operation not in EMPTY_OK_OPERATIONS:
        return False
    return isinstance(result.data, list) or bool(result.data)
