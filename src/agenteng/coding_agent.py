"""Local-only, single-tool Python coding agent harness (Prime / Code Mode style).

Runs strictly on the user's machine over ACP 1.1 stdio (never mounted on the
hosted Cloud Run server). Exposes ONE tool (`python`) backed by a persistent
`pydantic-monty` sandbox with workspace-jailed host helpers and a safety-first
permission policy:
  - `auto` (default): seamless for normal reads, edits and local dev/test
    commands; prompts via ACP `request_permission` before anything dangerous.
  - `strict`: prompts before every file write/edit and shell command.
  - `read-only`: blocks all file mutations and shell execution.
"""

from __future__ import annotations

import asyncio
import fnmatch
import os
import re
import shlex
import subprocess
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .engines import HTTPProvider, Provider
from .models import Request
from .service import Service

PermissionMode = Literal["auto", "strict", "read-only"]

MAX_STEPS = 16
MAX_CODE_BYTES = 16_000
MAX_FILE_BYTES = 128_000
MAX_OUTPUT_BYTES = 32_000
COMMAND_TIMEOUT_SECS = 30.0

IGNORED_DIRS = frozenset({".git", "node_modules", ".venv", "__pycache__", ".pytest_cache", "dist"})

SECRET_PATH_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*id_rsa*",
    "*id_ed25519*",
    ".aws/*",
    ".ssh/*",
    "*.credentials*",
)

SENSITIVE_WRITE_PATTERNS = (
    ".git/*",
    ".github/workflows/*",
    "Dockerfile",
    "docker-compose*",
    "cloudbuild.yaml",
)

DANGEROUS_CMD_PATTERNS = (
    re.compile(r"\brm\s+-[^\s]*[rf]", re.I),
    re.compile(r"\b(?:sudo|su|doas|chmod|chown|mkfs|dd|shutdown|reboot|killall)\b", re.I),
    re.compile(r"\bgit\s+(?:push|reset\s+--hard|clean\s+-[^\s]*f|rebase|checkout\s+--)\b", re.I),
    re.compile(r"\b(?:curl|wget)\b.*\|\s*(?:sh|bash|zsh|python)", re.I),
    re.compile(r"(?:^|[;&|])\s*(?:curl|wget|nc|netcat|ssh|scp|rsync)\b", re.I),
    re.compile(r">\s*/etc/|>\s*/usr/|>\s*~/", re.I),
)

SAFE_DEV_COMMANDS = frozenset(
    {
        "pytest",
        "python",
        "python3",
        "uv",
        "ruff",
        "npm",
        "npx",
        "node",
        "ls",
        "pwd",
        "cat",
        "head",
        "tail",
        "wc",
        "rg",
        "grep",
        "find",
        "git",
    }
)

PYTHON_TOOL = {
    "type": "function",
    "function": {
        "name": "python",
        "description": (
            "Execute Python in a persistent sandboxed kernel (variables persist across calls). "
            "Available functions: read(path), list_files(glob='*'), search(pattern, glob='*'), "
            "write(path, content), edit(path, old, new), run(command), agenteng(operation, **kwargs)."
        ),
        "parameters": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "Python code to execute"}},
            "required": ["code"],
            "additionalProperties": False,
        },
    },
}

PREAMBLE = """
def read(path):
    return _read(path)

def list_files(glob="*"):
    return _list_files(glob)

def search(pattern, glob="*"):
    return _search(pattern, glob)

def write(path, content):
    return _write(path, content)

def edit(path, old, new):
    return _edit(path, old, new)

def run(command):
    return _run(command)

def agenteng(operation, **kwargs):
    return _agenteng(operation, kwargs)
"""

SYSTEM_PROMPT = (
    "You are AgentEng Coding Agent, a minimal single-tool Python coding agent running locally "
    "inside the user's workspace. You have ONE tool: `python`, which runs in a persistent "
    "sandboxed Python kernel (variables persist across calls).\n"
    "Inside `python`, use these helpers:\n"
    "- read(path) -> str\n"
    "- list_files(glob='*') -> list[str]\n"
    "- search(pattern, glob='*') -> list[dict]\n"
    "- write(path, content) -> str\n"
    "- edit(path, old, new) -> str\n"
    "- run(command) -> dict(returncode, stdout, stderr)\n"
    "- agenteng(operation, **kwargs) -> dict (17 disciplines, 456+ tools, verify checklists, events)\n"
    "Prefer small, surgical edits and verify changes with tests when appropriate. "
    "Respond clearly and concisely once done."
)


def is_secret_path(rel_posix: str) -> bool:
    name = Path(rel_posix).name
    for pat in SECRET_PATH_PATTERNS:
        if fnmatch.fnmatch(rel_posix, pat) or fnmatch.fnmatch(name, pat):
            return True
    return False


def is_sensitive_write_path(rel_posix: str) -> bool:
    name = Path(rel_posix).name
    for pat in SENSITIVE_WRITE_PATTERNS:
        if fnmatch.fnmatch(rel_posix, pat) or fnmatch.fnmatch(name, pat):
            return True
    return False


def is_dangerous_command(command: str) -> bool:
    stripped = command.strip()
    if not stripped:
        return True
    if any(pat.search(stripped) for pat in DANGEROUS_CMD_PATTERNS):
        return True
    # Shell metacharacters that chain/pipe commands require review unless simple.
    if any(tok in stripped for tok in ("&&", "||", ";", "|", "`", "$(")):
        return True
    try:
        argv = shlex.split(stripped)
    except ValueError:
        return True
    if not argv:
        return True
    head = Path(argv[0]).name
    if head not in SAFE_DEV_COMMANDS:
        return True
    if (
        head == "git"
        and len(argv) > 1
        and argv[1] not in {"status", "diff", "log", "branch", "show"}
    ):
        return True
    return False


PermissionCallback = Callable[[str, str, dict[str, Any]], Awaitable[bool]]
EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]


@dataclass
class WorkspaceSandbox:
    """Workspace-jailed file and command host functions for the Monty Python kernel."""

    root: Path
    service: Service
    mode: PermissionMode = "auto"
    request_permission: PermissionCallback | None = None
    event_loop: asyncio.AbstractEventLoop | None = None
    on_event: EventCallback | None = None

    def __post_init__(self) -> None:
        self.root = self.root.resolve()

    def _resolve(self, raw_path: str) -> tuple[Path, str]:
        if not isinstance(raw_path, str) or not raw_path.strip() or "\x00" in raw_path:
            raise ValueError("Invalid path")
        candidate = (self.root / raw_path).resolve()
        try:
            rel = candidate.relative_to(self.root).as_posix()
        except ValueError as exc:
            raise PermissionError("Path escapes workspace root") from exc
        if is_secret_path(rel):
            raise PermissionError(f"Access to secret file '{rel}' is blocked")
        return candidate, rel

    def _check_sync_permission(
        self, action: str, title: str, details: dict[str, Any], dangerous: bool
    ) -> None:
        if self.mode == "read-only":
            raise PermissionError(f"Action '{action}' blocked in read-only mode")
        needs_prompt = self.mode == "strict" or dangerous
        if not needs_prompt:
            return
        if self.request_permission is None:
            raise PermissionError(f"Dangerous action '{title}' requires interactive user approval")
        # Run async permission callback from the synchronous Monty host callback.
        if self.event_loop is not None and self.event_loop.is_running():
            fut = asyncio.run_coroutine_threadsafe(
                self.request_permission(action, title, details), self.event_loop
            )
            allowed = fut.result(timeout=120)
        else:
            allowed = asyncio.run(self.request_permission(action, title, details))
        if not allowed:
            raise PermissionError(f"User declined: {title}")

    def read(self, path: str) -> str:
        target, rel = self._resolve(path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {rel}")
        raw = target.read_bytes()
        if len(raw) > MAX_FILE_BYTES:
            return raw[:MAX_FILE_BYTES].decode("utf-8", errors="replace") + "\n...[truncated]"
        return raw.decode("utf-8", errors="replace")

    def list_files(self, glob: str = "*") -> list[str]:
        found: list[str] = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in sorted(dirnames) if d not in IGNORED_DIRS]
            for name in sorted(filenames):
                full = Path(dirpath) / name
                rel = full.relative_to(self.root).as_posix()
                if is_secret_path(rel):
                    continue
                if fnmatch.fnmatch(rel, glob) or fnmatch.fnmatch(name, glob):
                    found.append(rel)
                    if len(found) >= 200:
                        return found
        return found

    def search(self, pattern: str, glob: str = "*") -> list[dict[str, Any]]:
        regex = re.compile(pattern)
        hits: list[dict[str, Any]] = []
        for rel in self.list_files(glob):
            try:
                text = (self.root / rel).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if regex.search(line):
                    hits.append({"path": rel, "line": lineno, "text": line[:200]})
                    if len(hits) >= 50:
                        return hits
        return hits

    def write(self, path: str, content: str) -> str:
        if not isinstance(content, str) or len(content.encode()) > MAX_FILE_BYTES:
            raise ValueError("Content exceeds 128 KB limit")
        target, rel = self._resolve(path)
        old_text = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
        dangerous = is_sensitive_write_path(rel)
        self._check_sync_permission(
            "write",
            f"Write {rel}",
            {"path": rel, "old_text": old_text, "new_text": content},
            dangerous=dangerous,
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {rel} ({len(content)} chars)"

    def edit(self, path: str, old: str, new: str) -> str:
        if not isinstance(old, str) or not old or not isinstance(new, str):
            raise ValueError("edit requires non-empty old and string new")
        target, rel = self._resolve(path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {rel}")
        current = target.read_text(encoding="utf-8", errors="replace")
        if old not in current:
            raise ValueError(f"Target text not found in {rel}")
        updated = current.replace(old, new, 1)
        dangerous = is_sensitive_write_path(rel)
        self._check_sync_permission(
            "edit",
            f"Edit {rel}",
            {"path": rel, "old_text": current, "new_text": updated},
            dangerous=dangerous,
        )
        target.write_text(updated, encoding="utf-8")
        return f"Edited {rel}"

    def run(self, command: str) -> dict[str, Any]:
        if not isinstance(command, str) or not command.strip():
            raise ValueError("Command cannot be empty")
        dangerous = is_dangerous_command(command)
        self._check_sync_permission(
            "run",
            f"Run command: {command[:120]}",
            {"command": command},
            dangerous=dangerous,
        )
        argv = shlex.split(command)
        proc = subprocess.run(
            argv,
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECS,
            shell=False,
        )
        return {
            "returncode": proc.returncode,
            "stdout": proc.stdout[:MAX_OUTPUT_BYTES],
            "stderr": proc.stderr[:MAX_OUTPUT_BYTES],
        }

    def agenteng(self, operation: str, kwargs: dict[str, Any] | None = None) -> dict[str, Any]:
        req = Request(operation=operation, **(kwargs or {}))  # type: ignore[arg-type]
        return self.service.lookup(req).model_dump(mode="json")

    def external_lookup(self) -> dict[str, Any]:
        return {
            "_read": self.read,
            "_list_files": self.list_files,
            "_search": self.search,
            "_write": self.write,
            "_edit": self.edit,
            "_run": self.run,
            "_agenteng": self.agenteng,
        }


def resolve_local_provider(service: Service) -> Provider:
    """Build a BYOK HTTPProvider from local environment variables."""
    api_key = (
        service.settings.model_api_key
        or os.getenv("OPENAI_API_KEY", "")
        or os.getenv("OPENROUTER_API_KEY", "")
    )
    if not api_key:
        raise RuntimeError(
            "No local LLM API key configured. Set AGENTENG_MODEL_API_KEY, OPENAI_API_KEY, "
            "or OPENROUTER_API_KEY to use local coding mode."
        )
    base_url = os.getenv("AGENTENG_MODEL_BASE_URL") or (
        "https://openrouter.ai/api/v1"
        if os.getenv("OPENROUTER_API_KEY") and not os.getenv("OPENAI_API_KEY")
        else "https://api.openai.com/v1"
    )
    model = service.settings.model or os.getenv("AGENTENG_MODEL") or "gpt-4o-mini"
    from dataclasses import replace

    local_settings = replace(
        service.settings,
        model_api_key=api_key,
        model_base_url=base_url,
        model=model,
    )
    return HTTPProvider(local_settings)


def run_coding_turn(
    *,
    prompt: str,
    sandbox: WorkspaceSandbox,
    provider: Provider,
    max_steps: int = MAX_STEPS,
    on_code: Callable[[str, Any], None] | None = None,
) -> str:
    """Run one single-tool Python coding turn inside a persistent pydantic-monty kernel."""
    import json

    from pydantic_monty import Monty

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
    with Monty(max_processes=1, checkout_timeout=5.0, request_timeout=60.0) as pool:
        with pool.checkout(
            limits={
                "max_memory": 32 * 1024 * 1024,
                "max_feed_duration_secs": 10.0,
                "max_suspensions": 64,
            }
        ) as kernel:
            kernel.feed_run(PREAMBLE)
            for _ in range(max_steps):
                resp = provider.complete(
                    messages, tools=[PYTHON_TOOL], max_tokens=1600, timeout=45.0
                )
                msg = resp["message"]
                calls = msg.get("tool_calls") or []
                if not calls:
                    return str(msg.get("content") or "").strip()
                messages.append(msg)
                for call in calls:
                    fn = call.get("function", {})
                    if fn.get("name") != "python":
                        result_text = json.dumps({"error": "Only the `python` tool is available."})
                    else:
                        try:
                            args = json.loads(fn.get("arguments") or "{}")
                            code = args.get("code", "")
                            if not isinstance(code, str) or len(code.encode()) > MAX_CODE_BYTES:
                                raise ValueError("Invalid or oversized Python code payload")
                            output = kernel.feed_run(
                                code, external_lookup=sandbox.external_lookup()
                            )
                            if on_code:
                                on_code(code, output)
                            result_text = json.dumps(output, ensure_ascii=False, default=str)
                            if len(result_text.encode()) > MAX_OUTPUT_BYTES:
                                result_text = result_text[:MAX_OUTPUT_BYTES] + "...[truncated]"
                        except Exception as exc:
                            result_text = json.dumps({"error": f"{type(exc).__name__}: {exc}"})
                    messages.append(
                        {"role": "tool", "tool_call_id": call["id"], "content": result_text}
                    )
            return "Reached step limit before final response."
