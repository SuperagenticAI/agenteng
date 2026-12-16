"""Factory Engineering: a local software factory scaffold.

``agenteng factory init DIR`` writes a factory.yaml (roles planner, coder, reviewer), one
example spec and a local log into DIR. ``up``, ``status`` and ``logs`` read and update
files in that directory only. Nothing here starts processes, calls a model or makes a
network request: the factory files are a contract your own agents read and append to.

The hosted REST, MCP and A2A services have no filesystem for callers, so they serve the
read-only overview and template, and report the file commands as local only.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import Request, Result
    from .service import Service

FACTORY_SECTIONS = ("template", "init", "up", "status", "logs")
CONFIG = "factory.yaml"
STATE_DIR = ".agenteng-factory"
STATE = "state.json"
LOG = "log.jsonl"
SPECS = "specs"
MAX_LOG_BYTES = 1024 * 1024
MAX_SPECS = 200

ROLES = [
    {"id": "planner", "does": "Turns a spec into a short list of tasks."},
    {"id": "coder", "does": "Implements one task and prepares a patch."},
    {"id": "reviewer", "does": "Runs the tests and reviews the patch before it merges."},
]

TEMPLATE = """\
# agenteng factory: a local scaffold. Edit freely.
# agenteng reads this file; it never starts agents or calls models for you.
version: 1
name: {name}
specs: specs
roles:
  - id: planner
    does: Turns a spec into a short list of tasks.
  - id: coder
    does: Implements one task and prepares a patch.
  - id: reviewer
    does: Runs the tests and reviews the patch before it merges.
"""

EXAMPLE_SPEC = """\
status: todo
# spec-1: example

Replace this with a real spec: the goal, acceptance criteria and the tests that prove it.
Set the first line to the stage, for example todo, planning, coding, in review or done.
"""

COMMANDS = [
    {
        "command": "agenteng factory init DIR",
        "summary": "Write factory.yaml, specs/ and a local log into DIR.",
    },
    {
        "command": "agenteng factory up [DIR]",
        "summary": "Validate factory.yaml and record the roles as ready, locally.",
    },
    {
        "command": "agenteng factory status [DIR]",
        "summary": "Roles and spec stages read from the files.",
    },
    {
        "command": "agenteng factory logs [DIR]",
        "summary": "Recent entries from the local factory log.",
    },
]

NOTES = [
    "Local files only: no processes are started, no model is called, nothing leaves the machine.",
    "init writes only into the directory you give and never overwrites without --force.",
    "Your agents report progress by appending JSON lines to .agenteng-factory/log.jsonl "
    '(for example {"role": "planner", "event": "spec-12 -> 4 tasks"}) and by editing the '
    "status line of each spec.",
]


class FactoryError(ValueError):
    """A local factory problem the CLI reports as an error."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def plan_files(root: Path) -> list[Path]:
    return [root / CONFIG, root / SPECS / "spec-1.md", root / STATE_DIR / LOG]


def _safe_target(path: Path) -> None:
    if path.is_symlink():
        raise FactoryError(f"{path} is a symlink; agenteng will not write through it.")
    if path.exists() and not path.is_file():
        raise FactoryError(f"{path} exists and is not a file.")


def append_log(root: Path, role: str, event: str) -> dict:
    folder = root / STATE_DIR
    if folder.is_symlink():
        raise FactoryError(f"{folder} is a symlink; agenteng will not write through it.")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / LOG
    _safe_target(target)
    entry = {"at": _now(), "role": role, "event": event}
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def init(root: Path, *, force: bool = False) -> dict:
    """Scaffold a factory into root. Refuses to overwrite unless force; never deletes."""
    if root.exists() and not root.is_dir():
        raise FactoryError(f"{root} exists and is not a directory.")
    config, spec, _log = plan_files(root)
    existing = [p for p in (config, spec) if p.exists() or p.is_symlink()]
    for path in (config, spec):
        if path.is_symlink():
            raise FactoryError(f"{path} is a symlink; agenteng will not write through it.")
    if existing and not force:
        names = ", ".join(str(p) for p in existing)
        verb = "exists" if len(existing) == 1 else "exist"
        raise FactoryError(f"{names} already {verb}; pass --force to overwrite.")
    for path in (config, spec):
        _safe_target(path)
    root.mkdir(parents=True, exist_ok=True)
    (root / SPECS).mkdir(exist_ok=True)
    name = re.sub(r"[^a-z0-9-]+", "-", root.resolve().name.casefold()).strip("-") or "factory"
    config.write_text(TEMPLATE.format(name=name), encoding="utf-8")
    spec.write_text(EXAMPLE_SPEC, encoding="utf-8")
    append_log(root, "factory", "created factory.yaml")
    return {
        "root": str(root),
        "created": [str(p) for p in plan_files(root)],
        "overwritten": [str(p) for p in existing],
        "roles": [r["id"] for r in ROLES],
    }


def load_config(root: Path) -> dict:
    """Parse the small YAML subset factory.yaml uses: scalars and a list of roles."""
    path = root / CONFIG
    if not path.is_file():
        raise FileNotFoundError(str(path))
    data: dict = {"roles": []}
    in_roles = False
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split(" #", 1)[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        if not line.startswith(" "):
            key, sep, value = line.partition(":")
            if not sep:
                raise FactoryError(f"{path}:{number}: expected 'key: value'.")
            in_roles = key.strip() == "roles"
            if not in_roles:
                data[key.strip()] = value.strip()
            continue
        if not in_roles:
            raise FactoryError(f"{path}:{number}: unexpected indentation.")
        item = line.strip()
        if item.startswith("- "):
            data["roles"].append({})
            item = item[2:]
        if not data["roles"]:
            raise FactoryError(f"{path}:{number}: role fields must follow '- id: NAME'.")
        key, sep, value = item.partition(":")
        if not sep:
            raise FactoryError(f"{path}:{number}: expected 'key: value'.")
        data["roles"][-1][key.strip()] = value.strip()
    ids = [r.get("id", "") for r in data["roles"]]
    if not ids or not all(ids):
        raise FactoryError(f"{path}: every role needs an id.")
    if len(set(ids)) != len(ids):
        raise FactoryError(f"{path}: role ids must be unique.")
    return data


def _read_state(root: Path) -> dict:
    path = root / STATE_DIR / STATE
    if not path.is_file():
        return {}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FactoryError(f"{path} is not valid JSON.") from exc
    return state if isinstance(state, dict) else {}


def up(root: Path) -> dict:
    config = load_config(root)
    roles = {r["id"]: "ready" for r in config["roles"]}
    folder = root / STATE_DIR
    if folder.is_symlink():
        raise FactoryError(f"{folder} is a symlink; agenteng will not write through it.")
    folder.mkdir(exist_ok=True)
    target = folder / STATE
    _safe_target(target)
    state = {"up": True, "since": _now(), "roles": roles}
    target.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    for role in roles:
        append_log(root, role, "ready")
    return {"root": str(root), "name": config.get("name"), **state}


def specs(root: Path, folder: str = SPECS) -> list[dict]:
    base = (root / folder).resolve()
    if not base.is_dir() or not base.is_relative_to(root.resolve()):
        return []
    rows = []
    for path in sorted(base.glob("*.md"))[:MAX_SPECS]:
        if path.is_symlink() or not path.is_file():
            continue
        first = path.read_text(encoding="utf-8", errors="replace").split("\n", 1)[0]
        key, sep, value = first.partition(":")
        stage = value.strip() if sep and key.strip() == "status" else "unknown"
        rows.append({"id": path.stem, "status": stage, "file": str(path.relative_to(base.parent))})
    return rows


def status(root: Path) -> dict:
    config = load_config(root)
    state = _read_state(root)
    ready = state.get("roles", {}) if state.get("up") else {}
    roles = [
        {"id": r["id"], "does": r.get("does", ""), "state": ready.get(r["id"], "not up")}
        for r in config["roles"]
    ]
    return {
        "root": str(root),
        "name": config.get("name"),
        "up": bool(state.get("up")),
        "since": state.get("since"),
        "roles_up": sum(1 for r in roles if r["state"] == "ready"),
        "roles": roles,
        "specs": specs(root, config.get("specs") or SPECS),
    }


def logs(root: Path, limit: int = 20) -> dict:
    load_config(root)
    path = root / STATE_DIR / LOG
    if not path.is_file():
        return {"root": str(root), "entries": []}
    size = path.stat().st_size
    with path.open("rb") as handle:
        if size > MAX_LOG_BYTES:
            handle.seek(size - MAX_LOG_BYTES)
            handle.readline()
        lines = handle.read().decode("utf-8", errors="replace").splitlines()
    entries = []
    for line in lines[-limit:]:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            entry = {"event": line}
        if isinstance(entry, dict):
            entries.append(
                {k: str(entry.get(k, "")) for k in ("at", "role", "event") if k in entry}
            )
    return {"root": str(root), "entries": entries}


def overview_data() -> dict:
    return {
        "discipline": {
            "id": "factory",
            "title": "Factory Engineering",
            "description": "Designing and operating software factories where agents take specs "
            "to reviewed, shipped code.",
        },
        "roles": ROLES,
        "template": TEMPLATE.format(name="my-factory"),
        "files": [CONFIG, f"{SPECS}/spec-1.md", f"{STATE_DIR}/{LOG}", f"{STATE_DIR}/{STATE}"],
        "commands": COMMANDS,
        "notes": NOTES,
        "related": ["agenteng learn factory", "agenteng tools --discipline factory"],
    }


def lookup(service: Service, request: Request) -> Result:
    """Hosted and offline lookups: the overview and template, never the file commands."""
    if request.section in {None, "template"}:
        return service.result(
            "Factory Engineering: agenteng factory init DIR writes factory.yaml with the roles "
            "planner, coder and reviewer, an example spec and a local log. up, status and logs "
            "work on those local files only; no agents are started and no model is called.",
            overview_data(),
        )
    return service.result(
        f"agenteng factory {request.section} works on local files, so it runs only in the "
        "local CLI. The hosted service has no filesystem for callers.",
        {"command": f"agenteng factory {request.section}", **overview_data()},
        status="unavailable",
    )
