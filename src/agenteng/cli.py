"""Public event CLI. Optional protocol and model dependencies load on demand."""

import asyncio
import json
import os
from pathlib import Path
from typing import get_args

import click
import httpx
from pydantic import ValidationError

from . import __version__
from .config import Settings
from .discovery import connection, validate_origin
from .models import Request, Result, canonical_city
from .output import (
    detected_agent,
    empty_but_valid,
    explicit_json,
    interactive_allowed,
    output_mode,
    stdin_is_tty,
    stdout_is_tty,
)
from .service import Service
from .tool_directory import DISCIPLINES, SITE_ONLY_DISCIPLINES, ToolKind


class AgentGroup(click.Group):
    """Click group whose errors are JSON objects on stderr when an agent asked for JSON."""

    def main(self, args=None, prog_name=None, complete_var=None, standalone_mode=True, **extra):
        import sys

        if not standalone_mode:
            return super().main(args, prog_name, complete_var, standalone_mode=False, **extra)
        argv = list(sys.argv[1:] if args is None else args)
        try:
            rv = super().main(argv, prog_name, complete_var, standalone_mode=False, **extra)
        except click.exceptions.Exit as exc:
            sys.exit(exc.exit_code)
        except click.exceptions.Abort:
            click.echo("Aborted!", err=True)
            sys.exit(1)
        except click.ClickException as exc:
            if wants_json_errors(argv):
                click.echo(json.dumps(error_payload(exc, argv)), err=True)
            else:
                exc.show()
            sys.exit(exc.exit_code)
        except KeyboardInterrupt:
            sys.exit(130)
        if isinstance(rv, int):
            sys.exit(rv)
        sys.exit(0)


def wants_json_errors(argv: list[str]) -> bool:
    """--json, AGENTENG_OUTPUT=json or an agent shell (AI_AGENT, CLAUDECODE, CURSOR_AGENT...)."""
    head = argv[: argv.index("--")] if "--" in argv else argv
    if "--json" in head:
        return True
    return explicit_json(None)


ERROR_HINTS = (
    ("No such command", "Run `agenteng capabilities` to list commands and options."),
    (
        "No such option",
        "Run `agenteng capabilities` or `agenteng COMMAND --help` for valid options.",
    ),
    ("Invalid value", "Use one of the listed values; `agenteng capabilities` lists every choice."),
    ("Missing argument", "Pass the missing argument; `agenteng COMMAND --help` shows the usage."),
    (
        "event_id is required",
        "List event IDs with `agenteng events`, or pass a city such as london.",
    ),
)


def error_payload(exc: click.ClickException, argv: list[str]) -> dict:
    """Stable error object: status, code, message, exit_code, hint and the command."""
    message = exc.format_message()
    usage = isinstance(exc, click.UsageError)
    hint = next((h for needle, h in ERROR_HINTS if needle in message), None)
    if hint is None:
        hint = (
            "Run `agenteng capabilities` for commands and options."
            if usage
            else "Check the message; `agenteng COMMAND --help` shows the usage."
        )
    command = getattr(getattr(exc, "ctx", None), "command_path", None) or "agenteng"
    return {
        "status": "error",
        "error": {
            "code": "usage_error" if usage else "error",
            "message": message,
            "exit_code": exc.exit_code,
            "hint": hint,
            "command": command,
        },
    }


@click.group(
    cls=AgentGroup,
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(__version__)
@click.option(
    "--catalogue", type=click.Path(exists=True, dir_okay=False), help="Local public catalogue JSON."
)
@click.option("--remote", help="HTTP service base URL (otherwise use bundled offline catalogue).")
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    help="Print the shared structured Result JSON (also used when stdout is not a TTY).",
)
@click.option(
    "--fields",
    "fields",
    help="Only these top-level Result fields in JSON, comma-separated (for example answer,data).",
)
@click.option(
    "--no-input",
    "no_input",
    is_flag=True,
    help="Never open menus or pickers (also AGENTENG_NO_INPUT=1, --json or an agent shell).",
)
@click.option("--list-disciplines", "site_shortcut", flag_value="disciplines", hidden=True)
@click.option("--themes", "site_shortcut", flag_value="disciplines", hidden=True)
@click.option("--list-cities", "site_shortcut", flag_value="discover", hidden=True)
@click.option("--info", "site_shortcut", flag_value="about", hidden=True)
@click.option("--agent-to-agent", "site_shortcut", flag_value="a2a-talks", hidden=True)
@click.pass_context
def main(ctx, catalogue, remote, as_json, fields, no_input, site_shortcut):
    """Agent Engineering HQ events, CLI, MCP and A2A.

    Run with no arguments in a terminal to open the interactive menu.
    Human-readable cards are the default on a TTY; agents get Result JSON via
    --json (before or after the command), AGENTENG_OUTPUT=json, a pipe, or an
    AI agent shell (AI_AGENT, CLAUDECODE, CURSOR_AGENT and similar). Errors are
    then a JSON object on stderr. `agenteng capabilities` describes every command.
    """
    ctx.ensure_object(dict)
    ctx.obj.update(
        catalogue=catalogue,
        remote=remote,
        as_json=as_json,
        no_input=no_input,
        fields=parse_fields(fields),
    )
    if ctx.invoked_subcommand is None and site_shortcut:
        # Website wording (`agenteng --list-disciplines`) runs the real command.
        # The site prints its disciplines under both --themes and --list-disciplines.
        ctx.invoke(main.commands[site_shortcut])
        return
    if ctx.invoked_subcommand is None:
        if interactive_allowed(ctx):
            from .interactive import run_menu

            run_menu(ctx)
        else:
            click.echo(ctx.get_help())


def parse_fields(value: str | None) -> tuple[str, ...] | None:
    if not value:
        return None
    from .models import Result as _Result

    names = tuple(dict.fromkeys(f.strip() for f in value.split(",") if f.strip()))
    unknown = [n for n in names if n not in _Result.model_fields]
    if unknown:
        raise click.BadParameter(
            f"unknown field(s) {', '.join(unknown)}; choose from {', '.join(_Result.model_fields)}",
            param_hint="--fields",
        )
    return names or None


def execute(ctx, request: Request) -> Result:
    """Run one request locally or against --remote; raises transport errors."""
    token = os.getenv("AGENTENG_OPERATOR_TOKEN", "")
    if ctx.obj["remote"]:
        headers = {"Authorization": "Bearer " + token} if token else {}
        response = httpx.post(
            validate_origin(ctx.obj["remote"]) + "/v1/query",
            json=request.model_dump(mode="json", exclude_defaults=True),
            headers=headers,
            timeout=50,
        )
        response.raise_for_status()
        return Result.model_validate(response.json())
    settings = Settings.from_env()
    if ctx.obj["catalogue"]:
        from dataclasses import replace

        settings = replace(settings, catalogue_path=ctx.obj["catalogue"])
    return asyncio.run(Service(settings).execute(request, token=token))


def dispatch(ctx, payload, output=None, *, quiet=False):
    try:
        request = Request.model_validate(payload)
        result = execute(ctx, request)
    except (ValidationError, ValueError, OSError, httpx.HTTPError) as exc:
        raise click.ClickException(str(exc)) from exc
    return show(ctx, request, result, output, quiet=quiet)


def show(ctx, request, result, output=None, *, quiet=False):
    """Print one Result as JSON or rich output and set the exit code."""
    empty_ok = empty_but_valid(result, request.operation)
    if quiet and (result.status == "ok" or empty_ok):
        return result
    if output and result.artifact:
        try:
            Path(output).write_bytes(result.artifact.encode())
        except OSError as exc:
            raise click.ClickException("Cannot create output; choose a new writable file.") from exc
    forced_json = bool(ctx.obj["as_json"]) or output_mode() == "json"
    agent_shell = output_mode() != "text" and detected_agent() is not None
    fields = ctx.obj.get("fields")
    if forced_json or (not (result.artifact and not output) and fields):
        click.echo(result_json(result, fields))
    elif result.artifact and not output:
        click.echo(result.artifact, nl=False)
    elif not stdout_is_tty() or agent_shell:
        click.echo(result_json(result, fields))
    else:
        from .render import render_result

        render_result(result, request.operation)
    if result.status != "ok" and not empty_ok:
        # 3: unknown ID or no single match (not_found). 1: unavailable or error.
        ctx.exit(EXIT_NOT_FOUND if result.status == "not_found" else 1)
    return result


EXIT_NOT_FOUND = 3


def result_json(result: Result, fields: tuple[str, ...] | None = None) -> str:
    """Result JSON, optionally only the named top-level fields (--fields answer,data)."""
    payload = result.model_dump(mode="json")
    if fields:
        payload = {k: v for k, v in payload.items() if k in fields}
        return json.dumps(payload, indent=2, ensure_ascii=False)
    return result.model_dump_json(indent=2)


RESULT_FIELDS = tuple(Result.model_fields)


@main.command()
@click.option("--all", "show_all", is_flag=True, hidden=True)
@click.option("--london-2027", "edition", flag_value="london-2027", hidden=True)
@click.option("--sf-2027", "edition", flag_value="sf-2027", hidden=True)
@click.pass_context
def disciplines(ctx, show_all=False, edition=None):
    """List the site's disciplines, tool counts and available filters."""
    dispatch(ctx, dict(operation="disciplines"))


ALL_DISCIPLINE_CHOICES = [*list(DISCIPLINES), *SITE_ONLY_DISCIPLINES]


@main.command()
@click.argument("discipline", required=False, type=click.Choice(ALL_DISCIPLINE_CHOICES))
@click.option(
    "--search", "query", default="", help="Search learning resources by discipline or keyword."
)
@click.pass_context
def learn(ctx, discipline, query):
    """Explore offline learning resources, talks, tools and practices across the site disciplines.

    DISCIPLINE is optional, for example harness, context, memory, eval, protocol, code, factory, frontier, goal, verification or decision.
    """
    dispatch(ctx, dict(operation="learn", discipline=discipline, query=query))


@main.group(invoke_without_command=True)
@click.pass_context
def verify(ctx):
    """Verification Engineering: readiness checklist, release gates, plans and agent card checks."""
    if ctx.invoked_subcommand is None:
        dispatch(ctx, dict(operation="verify"))


@verify.command("checklist")
@click.option("--area", help="Only one area, for example safety, reliability or release.")
@click.pass_context
def verify_checklist(ctx, area):
    """Production-readiness checklist for an agent system, by area."""
    dispatch(ctx, dict(operation="verify", section="checklist", topic=area))


@verify.command("gates")
@click.pass_context
def verify_gates(ctx):
    """Release gates: which checks block a release and which only advise."""
    dispatch(ctx, dict(operation="verify", section="gates"))


@verify.command("plan")
@click.argument("goal", nargs=-1, required=True)
@click.pass_context
def verify_plan(ctx, goal):
    """A verification plan template for one agent goal.

    GOAL is plain text, for example "a coding agent that fixes failing tests".
    """
    dispatch(ctx, dict(operation="verify", section="plan", query=" ".join(goal)))


@verify.command("a2a")
@click.argument("target", required=False)
@click.pass_context
def verify_a2a(ctx, target):
    """Read-only check of an A2A agent card from an HTTPS URL or a local JSON file.

    TARGET defaults to the public AgentEng A2A agent (AGENTENG_PUBLIC_URL,
    https://a2a.agentengineering.world unless set).
    A bare origin such as https://agent.example checks /.well-known/agent-card.json.
    One GET, no credentials or cookies, no redirects, 10 second timeout, 256 KiB cap.
    Nothing is stored. Runs locally only, never through --remote.
    """
    from .verify import MAX_CARD_BYTES, card_result, card_url, fetch_card

    if not target:
        target = Settings.from_env().public_url
    request = Request(operation="verify", section="a2a", query=target)
    if ctx.obj["remote"]:
        raise click.ClickException("agenteng verify a2a runs locally only; drop --remote.")
    path = Path(target).expanduser()
    try:
        if "://" not in target and path.is_file():
            if path.stat().st_size > MAX_CARD_BYTES:
                raise ValueError("The agent card is larger than 256 KiB.")
            raw, label = path.read_bytes(), str(path)
        else:
            label = card_url(target)
            raw = fetch_card(label)
        settings = Settings.from_env()
        if ctx.obj["catalogue"]:
            from dataclasses import replace

            settings = replace(settings, catalogue_path=ctx.obj["catalogue"])
        result = card_result(Service(settings), label, raw)
    except (ValueError, OSError, httpx.HTTPError) as exc:
        raise click.ClickException(str(exc)) from exc
    show(ctx, request, result)


@main.group(invoke_without_command=True)
@click.pass_context
def decision(ctx):
    """Decision Engineering: System 1, System 2 and the confidence router. No model calls."""
    if ctx.invoked_subcommand is None:
        dispatch(ctx, dict(operation="decision"))


@decision.command("system1")
@click.pass_context
def decision_system1(ctx):
    """System 1: fast, intuitive. Cached policy, low latency, for routine low risk calls."""
    dispatch(ctx, dict(operation="decision", section="system1"))


@decision.command("system2")
@click.pass_context
def decision_system2(ctx):
    """System 2: slow, deliberate. Plan, verify, commit, for high stakes calls."""
    dispatch(ctx, dict(operation="decision", section="system2"))


@decision.command("route")
@click.option(
    "--confidence",
    type=click.FloatRange(0, 1),
    help="Route one call with this confidence (0 to 1). Omit to see the rule.",
)
@click.option(
    "--threshold",
    type=click.FloatRange(0, 1),
    help="Confidence needed for System 1. Default 0.8, an example; set yours from calibration.",
)
@click.option(
    "--stakes",
    type=click.Choice(["low", "high"]),
    help="High stakes always route to System 2.",
)
@click.pass_context
def decision_route(ctx, confidence, threshold, stakes):
    """Route by confidence: at or above the threshold to System 1, below it to System 2.

    Deterministic: the same inputs always give the same route.
    """
    payload = dict(operation="decision", section="route")
    for key, value in (("confidence", confidence), ("threshold", threshold), ("stakes", stakes)):
        if value is not None:
            payload[key] = value
    dispatch(ctx, payload)


@main.group(invoke_without_command=True)
@click.pass_context
def factory(ctx):
    """Factory Engineering: scaffold a local software factory, then read its status and logs."""
    if ctx.invoked_subcommand is None:
        dispatch(ctx, dict(operation="factory"))


def _local_service(ctx) -> Service:
    settings = Settings.from_env()
    if ctx.obj["catalogue"]:
        from dataclasses import replace

        settings = replace(settings, catalogue_path=ctx.obj["catalogue"])
    return Service(settings)


def _factory_local(ctx, section, root, run, answer):
    """Run one local factory command and print its Result. Never uses --remote."""
    from .factory import CONFIG, FactoryError

    if ctx.obj["remote"]:
        raise click.ClickException(
            f"agenteng factory {section} works on local files only; drop --remote."
        )
    request = Request(operation="factory", section=section)
    service = _local_service(ctx)
    try:
        data = run()
    except FileNotFoundError:
        result = service.result(
            f"No {CONFIG} in {root}. Run `agenteng factory init DIR` first, then pass DIR.",
            {"root": str(root), "command": "agenteng factory init DIR"},
            status="not_found",
        )
    except (FactoryError, OSError) as exc:
        raise click.ClickException(str(exc)) from exc
    else:
        result = service.result(answer(data), data)
    show(ctx, request, result)


@factory.command("init")
@click.argument("directory", required=False, type=click.Path(path_type=Path))
@click.option(
    "--force", is_flag=True, help="Overwrite factory.yaml and specs/spec-1.md if present."
)
@click.pass_context
def factory_init(ctx, directory, force):
    """Write factory.yaml (roles planner, coder, reviewer), an example spec and a local log.

    Files go only into DIRECTORY. Without DIRECTORY this is a dry run that writes nothing.
    Existing files are never overwritten without --force, and nothing is deleted.
    No agents are started and no model is called.
    """
    from .factory import ROLES, TEMPLATE, init, plan_files

    roles = ", ".join(r["id"] for r in ROLES)
    if directory is None:
        target = Path("DIR")
        _factory_local(
            ctx,
            "init",
            target,
            lambda: {
                "dry_run": True,
                "would_create": [str(p) for p in plan_files(target)],
                "roles": [r["id"] for r in ROLES],
                "template": TEMPLATE.format(name="my-factory"),
            },
            lambda _data: (
                "Dry run, nothing written. `agenteng factory init DIR` creates "
                f"factory.yaml (roles: {roles}), specs/spec-1.md and a local log in DIR."
            ),
        )
        return
    _factory_local(
        ctx,
        "init",
        directory,
        lambda: init(directory, force=force),
        lambda data: (
            f"Created factory.yaml in {data['root']}. Roles: {roles}. "
            "Local log ready. No agents were started and no model was called."
        ),
    )


@factory.command("up")
@click.argument("directory", default=".", type=click.Path(path_type=Path))
@click.pass_context
def factory_up(ctx, directory):
    """Validate factory.yaml and record each role as ready in the local state file.

    agenteng does not start agent processes or call models: your own agents read
    factory.yaml and append to the log. DIRECTORY defaults to the current directory.
    """
    from .factory import up

    _factory_local(
        ctx,
        "up",
        directory,
        lambda: up(directory),
        lambda data: (
            ", ".join(f"{role} ready" for role in data["roles"])
            + ". Recorded locally in .agenteng-factory/state.json; no agents were started."
        ),
    )


@factory.command("status")
@click.argument("directory", default=".", type=click.Path(path_type=Path))
@click.pass_context
def factory_status(ctx, directory):
    """Roles and spec stages, read from factory.yaml, the state file and specs/*.md."""
    from .factory import status

    def answer(data):
        up_line = (
            f"{data['roles_up']} roles up"
            if data["up"]
            else "Not up; run `agenteng factory up` to mark roles ready"
        )
        stages = "; ".join(f"{s['id']} {s['status']}" for s in data["specs"]) or "no specs"
        return f"{up_line}. Specs: {stages}."

    _factory_local(ctx, "status", directory, lambda: status(directory), answer)


@factory.command("logs")
@click.argument("directory", default=".", type=click.Path(path_type=Path))
@click.option(
    "--limit",
    type=click.IntRange(1, 200),
    default=20,
    show_default=True,
    help="How many recent entries to show.",
)
@click.pass_context
def factory_logs(ctx, directory, limit):
    """Recent entries from .agenteng-factory/log.jsonl, oldest first."""
    from .factory import logs

    def answer(data):
        lines = [f"{e.get('role', '')} {e.get('event', '')}".strip() for e in data["entries"]]
        return "; ".join(lines) if lines else "No log entries yet."

    _factory_local(ctx, "logs", directory, lambda: logs(directory, limit), answer)


@main.command()
@click.option(
    "--discipline", type=click.Choice(ALL_DISCIPLINE_CHOICES), help="Only tools in this discipline."
)
@click.option(
    "--kind", type=click.Choice(list(get_args(ToolKind))), help="Only tools of this kind."
)
@click.option(
    "--category", help="Exact source category; use agenteng --json disciplines to find categories."
)
@click.option("--search", "query", default="", help="Match names, aliases, IDs and category tags.")
@click.option(
    "--limit",
    type=click.IntRange(1, 100),
    default=20,
    show_default=True,
    help="Tools per page.",
)
@click.option(
    "--offset", type=click.IntRange(0, 10000), default=0, help="Skip this many tools (next page)."
)
@click.option(
    "--status",
    "tool_status",
    type=click.Choice(["listed", "hold", "deprecated", "all"]),
    default="listed",
    show_default=True,
    help="Listing status to show; all shows every status.",
)
@click.pass_context
def tools(ctx, discipline, kind, category, query, limit, offset, tool_status):
    """Browse the full tool directory offline; alphabetical, paginated and model-free."""
    dispatch(
        ctx,
        dict(
            operation="tools",
            discipline=discipline,
            kind=kind,
            category=category,
            query=query,
            limit=limit,
            offset=offset,
            tool_status=tool_status,
        ),
    )


@main.command()
@click.argument("tool_id")
@click.pass_context
def tool(ctx, tool_id):
    """Read a tool's links, tags, aliases and source provenance.

    TOOL_ID is a tool ID from agenteng tools, for example langgraph.
    """
    dispatch(ctx, dict(operation="tool", tool_id=tool_id))


def local_service(ctx):
    """Build a local Service for ID resolution helpers."""
    from dataclasses import replace

    settings = Settings.from_env()
    if ctx.obj.get("catalogue"):
        settings = replace(settings, catalogue_path=ctx.obj["catalogue"])
    return Service(settings)


def resolve_talk(ctx, identifier: str, event_id: str | None = None):
    """Resolve a session or speaker identifier to a talk session row.

    Exact session or speaker IDs win over text search: IDs such as
    ``agenteng-london-2026-14`` share most tokens with other talks.
    """

    from .service import OLD_GALLERY_SLUGS

    identifier = OLD_GALLERY_SLUGS.get(identifier, identifier)

    def talk_rows(query: str) -> list[dict]:
        rows: list[dict] = []
        for operation in ("talks", "gallery"):
            payload = dict(operation=operation, event_id=event_id, query=query, limit=100)
            if operation == "gallery":
                payload["include_a2a"] = True
            if ctx.obj.get("remote"):
                result = dispatch(ctx, payload, quiet=True)
            else:
                result = local_service(ctx).lookup(Request(**payload))
            if isinstance(result.data, list):
                seen = {r.get("slug") or r.get("id") for r in rows}
                rows += [r for r in result.data if (r.get("slug") or r.get("id")) not in seen]
        return rows

    exact = [
        row
        for row in talk_rows("")
        if identifier in {row.get("slug"), row.get("id"), row.get("speaker_id")}
    ]
    if exact:
        return exact[0]
    rows = talk_rows(identifier)
    if len(rows) == 1:
        return rows[0]
    return None


def city_shortcuts(command):
    """Hidden city/edition flags, as written on the website, for ``--city`` and edition IDs."""
    command = click.option("--london", "city", flag_value="London", hidden=True)(command)
    return click.option("--sf", "--san-francisco", "city", flag_value="San Francisco", hidden=True)(
        command
    )


def edition_shortcuts(command):
    """Hidden edition flags (``--london-2027``, ``--london-2026``, ``--sf-2027``) as on the website."""
    command = click.option(
        "--london-2027", "edition_id", flag_value="agenteng-london-2027", hidden=True
    )(command)
    command = click.option(
        "--london-2026", "edition_id", flag_value="agenteng-london-2026", hidden=True
    )(command)
    return click.option("--sf-2027", "edition_id", flag_value="agenteng-sf-2027", hidden=True)(
        command
    )


def city_event_id(ctx, city: str) -> str:
    """Pick a city's event: the conference if the city has one, else the next upcoming, else the most recent."""
    result = dispatch(ctx, dict(operation="events", city=city), quiet=True)
    rows = result.data if result.status == "ok" and isinstance(result.data, list) else []
    if not rows:
        raise click.ClickException(f"No published events in {city}.")
    conference = next((e for e in rows if e.get("id") == "agenteng-london-2026"), None)
    if conference and city == "London":
        return conference["id"]
    ahead = sorted(
        (e for e in rows if e.get("state") in {"ongoing", "upcoming"}),
        key=lambda e: (e.get("state") != "ongoing", e.get("date") or ""),
    )
    if ahead:
        return ahead[0]["id"]
    return max(rows, key=lambda e: e.get("date") or "")["id"]


def event_or_city(ctx, event_id: str | None, city: str | None = None) -> str | None:
    """An EVENT_ID argument may also be a city (``london``, ``san-francisco``)."""
    if event_id:
        named = canonical_city(event_id)
        if named in {"London", "San Francisco"}:
            return city_event_id(ctx, named)
        return event_id
    if city:
        return city_event_id(ctx, canonical_city(city))
    return None


@main.command()
@click.argument("where", metavar="[CITY]", required=False)
@click.option("--city", help="London or San Francisco (slugs such as san-francisco work).")
@city_shortcuts
@click.option("--upcoming", "--next", is_flag=True, help="Only upcoming events.")
@click.option("--past", "--history", "--previous", is_flag=True, help="Only past events.")
@click.option(
    "--latest", is_flag=True, help="Only the most recently held event in the selected city."
)
@click.pass_context
def events(ctx, where, city, upcoming, past, latest):
    """List events with published date precision and current state.

    CITY is optional: London or San Francisco (slugs such as san-francisco work).
    """
    dispatch(
        ctx,
        dict(
            operation="events",
            city=city or where,
            upcoming=upcoming,
            past=past,
            latest=latest,
        ),
    )


@main.command()
@click.argument("event_id", required=False)
@city_shortcuts
@edition_shortcuts
@click.option("--json", "as_json_local", is_flag=True, hidden=True)
@click.pass_context
def event(ctx, event_id, city=None, edition_id=None, as_json_local=False):
    """Read one event by its published ID (or a city: london, san-francisco).

    EVENT_ID is an event ID from agenteng events, or a city. Omit it in a terminal to pick one.
    """
    from .interactive import require_event_id

    if as_json_local:
        ctx.obj["as_json"] = True
    event_id = edition_id or event_or_city(ctx, event_id, city)
    dispatch(ctx, dict(operation="event", event_id=require_event_id(ctx, event_id)))


@main.command()
@click.argument("event_id", required=False)
@click.option("--topic", help="Only sessions matching this text, for example memory.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["json", "ics"]),
    default="json",
    show_default=True,
    help="json for Result JSON, ics for a calendar file.",
)
@click.option(
    "--output", type=click.Path(dir_okay=False), help="Write an .ics calendar when --format ics."
)
@city_shortcuts
@edition_shortcuts
@click.pass_context
def agenda(ctx, event_id, topic, output_format, output, city=None, edition_id=None):
    """Read an event's public agenda; optionally export .ics.

    EVENT_ID is an event ID or a city (london, san-francisco). Omit it in a terminal to pick one.
    """
    from .interactive import require_event_id

    event_id = edition_id or event_or_city(ctx, event_id, city)
    dispatch(
        ctx,
        dict(
            operation="agenda",
            event_id=require_event_id(ctx, event_id),
            topic=topic,
            format=output_format,
        ),
        output,
    )


@main.command()
@click.option("--event", "event_id", help="Only speakers at this event ID.")
@click.option("--city", help="Only speakers in London or San Francisco.")
@city_shortcuts
@edition_shortcuts
@click.option("--search", "query", default="", help="Match name, company, talk title or abstract.")
@click.pass_context
def speakers(ctx, event_id, city, query, edition_id=None):
    """List published speakers with roles, companies, talks and abstracts."""
    dispatch(
        ctx, dict(operation="speakers", event_id=edition_id or event_id, city=city, query=query)
    )


@main.command("speaker")
@click.argument("speaker_id")
@click.option("--event", "event_id", help="Event ID, when the speaker appears at more than one.")
@click.pass_context
def speaker_detail(ctx, speaker_id, event_id):
    """Read one speaker: bio fields, links, projects, disciplines and full abstract.

    SPEAKER_ID is a speaker ID from agenteng speakers, for example samuel-colvin.
    """
    dispatch(ctx, dict(operation="speaker", speaker_id=speaker_id, event_id=event_id))


@main.command("inspect", hidden=True)
@click.option("--speaker", "speaker_id", required=True, help="Speaker ID, as on the website.")
@click.option("--event", "event_id")
@click.pass_context
def inspect_speaker(ctx, speaker_id, event_id):
    """Website wording for `agenteng speaker SPEAKER_ID`."""
    ctx.invoke(speaker_detail, speaker_id=speaker_id, event_id=event_id)


def _listing_options(command):
    for decorator in reversed(
        [
            click.argument("slug", required=False),
            click.option(
                "--city", help="Only items in this city, for example London or San Francisco."
            ),
            click.option("--event", "event_id", help="Only items from this event ID."),
            click.option(
                "--topic", help="Only items on this topic or discipline, for example Code."
            ),
            click.option("--search", "query", default="", help="Match title, abstract or speaker."),
            click.option("--speaker", "speaker_id", help="Only items by this speaker ID."),
        ]
    ):
        command = decorator(command)
    return command


LIMIT_OPTION = click.option(
    "--limit",
    default=20,
    show_default=True,
    type=click.IntRange(1, 100),
    help="Maximum items to list.",
)


@main.command()
@_listing_options
@click.option(
    "--a2a",
    "include_a2a",
    is_flag=True,
    help="Also list the AI-generated A2A talks, after the event videos.",
)
@LIMIT_OPTION
@city_shortcuts
@click.pass_context
def gallery(ctx, slug, city, event_id, topic, query, speaker_id, include_a2a, limit):
    """List the video gallery, or read one item by SLUG.

    Mirrors agentengineering.world/gallery: the London 2026 recordings
    (the welcome video, published talks, lightning talks, and any talk still
    marked recording coming soon) and the San Francisco event recaps. A2A
    talks are AI-generated and only appear with --a2a or --city Online, after
    the event videos.
    """
    if slug:
        ctx.invoke(talk_detail, identifier=slug, event_id=event_id, query="")
        return
    dispatch(
        ctx,
        dict(
            operation="gallery",
            city=city,
            event_id=event_id,
            topic=topic,
            query=query,
            speaker_id=speaker_id,
            include_a2a=include_a2a,
            limit=limit,
        ),
    )


@main.command()
@_listing_options
@LIMIT_OPTION
@city_shortcuts
@click.pass_context
def talks(ctx, slug, city, event_id, topic, query, speaker_id, limit):
    """List programme talks with full abstracts, or read one talk by SLUG.

    Every speaker talk: AgentEng London 2026, Code Engineering San Francisco
    and the Harness Engineering San Francisco sessions, each with its
    recording status. For videos use agenteng gallery. SLUG is a gallery
    slug, session ID or speaker ID.
    """
    if slug:
        ctx.invoke(talk_detail, identifier=slug, event_id=event_id, query="")
        return
    dispatch(
        ctx,
        dict(
            operation="talks",
            city=city,
            event_id=event_id,
            topic=topic,
            query=query,
            speaker_id=speaker_id,
            limit=limit,
        ),
    )


@main.command("talk")
@click.argument("identifier", required=False)
@click.option("--event", "event_id", help="Only look in this event ID.")
@click.option("--search", "query", default="", help="Find the talk by title or abstract text.")
@click.pass_context
def talk_detail(ctx, identifier, event_id, query):
    """Read one talk by talk slug, session ID, speaker ID, or --search text.

    IDENTIFIER is a gallery slug, session ID or speaker ID from agenteng talks
    or agenteng gallery.
    """
    payload = dict(operation="talk", event_id=event_id, query=query)
    if identifier:
        row = resolve_talk(ctx, identifier, event_id)
        if row:
            payload["session_id"] = row.get("slug") or row["id"]
            payload["query"] = ""
        elif not query:
            payload["query"] = identifier
    dispatch(ctx, payload)


@main.command()
@click.option("--event", "event_id", help="Only FAQ entries for this event ID.")
@click.option("--search", "query", default="", help="Match FAQ question or answer text.")
@click.pass_context
def faq(ctx, event_id, query):
    """Read published FAQ answers from the conference website."""
    dispatch(ctx, dict(operation="faq", event_id=event_id, query=query))


@main.command()
@click.argument("event_id", required=False)
@city_shortcuts
@edition_shortcuts
@click.pass_context
def venue(ctx, event_id, city=None, edition_id=None):
    """Read venue address, directions, arrival times, help contacts and accessibility notes.

    EVENT_ID is an event ID or a city (london, san-francisco). Omit it in a terminal to pick one.
    --london-2027 (or --london-2026, --sf-2027) picks that edition.
    """
    from .interactive import require_event_id

    event_id = edition_id or event_or_city(ctx, event_id, city)
    dispatch(ctx, dict(operation="venue", event_id=require_event_id(ctx, event_id)))


@main.command()
@click.option("--city", help="Only sponsors in London or San Francisco.")
@city_shortcuts
@click.pass_context
def sponsors(ctx, city):
    """List published sponsors and London support options."""
    dispatch(ctx, dict(operation="sponsors", city=city))


@main.command()
@click.pass_context
def conduct(ctx):
    """Read the published code of conduct summary and report contact."""
    dispatch(ctx, dict(operation="conduct"))


@main.command()
@click.option(
    "--disciplines",
    "show_disciplines",
    is_flag=True,
    help="List the engineering disciplines instead (same as agenteng disciplines).",
)
@click.pass_context
def themes(ctx, show_disciplines):
    """List the London programme tracks from the website."""
    if show_disciplines:
        ctx.invoke(disciplines)
        return
    dispatch(ctx, dict(operation="themes"))


AT_HELP = "Pretend it is this time: ISO (2026-10-16T10:15) or HH:MM on the event day."


@main.command("now")
@click.argument("event_id", required=False)
@click.option("--at", "at", help=AT_HELP)
@click.option("--screen", is_flag=True, help="Full-screen venue display; same as `agenteng live`.")
@city_shortcuts
@click.pass_context
def now_cmd(ctx, event_id, at, screen, city=None):
    """Show what is on now from the published timed agenda.

    EVENT_ID is an event ID or a city; defaults to the live conference.
    """
    event_id = event_or_city(ctx, event_id, city)
    if screen:
        ctx.invoke(live_cmd, event_id=event_id, at=at)
        return
    dispatch(ctx, dict(operation="now", event_id=event_id, at=resolve_at(ctx, at, event_id)))


@main.command("next")
@click.argument("event_id", required=False)
@click.option("--at", "at", help=AT_HELP)
@city_shortcuts
@click.pass_context
def next_cmd(ctx, event_id, at, city=None):
    """Show the next published session from the timed agenda.

    EVENT_ID is an event ID or a city; defaults to the live conference.
    """
    event_id = event_or_city(ctx, event_id, city)
    dispatch(ctx, dict(operation="next", event_id=event_id, at=resolve_at(ctx, at, event_id)))


def resolve_at(ctx, at: str | None, event_id: str | None):
    """Parse --at. HH:MM uses the event's own date; no offset means event local time."""
    if not at:
        return None
    import re
    from datetime import datetime

    if re.fullmatch(r"\d{1,2}:\d{2}", at.strip()):
        snapshot = dispatch(ctx, dict(operation="live", event_id=event_id), quiet=True)
        day = (
            (snapshot.data.get("event") or {}).get("date")
            if isinstance(snapshot.data, dict)
            else None
        )
        if not day:
            raise click.ClickException("--at HH:MM needs an event with a published date.")
        at = f"{day}T{int(at.split(':')[0]):02d}:{at.split(':')[1]}"
    try:
        return datetime.fromisoformat(at.strip()).isoformat()
    except ValueError as exc:
        raise click.ClickException("--at must be ISO time (2026-10-16T10:15) or HH:MM.") from exc


@main.command("live")
@click.option("--event", "event_id", help="Event ID or city; defaults to the live conference.")
@click.option(
    "--refresh",
    type=click.IntRange(1, 3600),
    default=30,
    show_default=True,
    help="Seconds between screen refreshes.",
)
@click.option("--at", "at", help=AT_HELP + " The clock then runs forward from it.")
@click.option("--once", is_flag=True, help="Draw one frame and exit (no full screen).")
@city_shortcuts
@click.pass_context
def live_cmd(ctx, event_id=None, refresh=30, at=None, once=False, city=None):
    """Full-screen now/next board for venue screens. Ctrl-C exits.

    Piped or with --json it prints one Result JSON snapshot instead.
    """
    from .output import use_json

    event_id = event_or_city(ctx, event_id, city)
    start_at = resolve_at(ctx, at, event_id)
    payload = dict(operation="live", event_id=event_id, at=start_at)
    if use_json(ctx):
        dispatch(ctx, payload)
        return
    from .render import run_live_screen

    try:
        run_live_screen(ctx, payload, refresh=refresh, once=once)
    except (ValidationError, ValueError, OSError, httpx.HTTPError) as exc:
        raise click.ClickException(str(exc)) from exc


@main.command()
@click.argument("event_id", required=False)
@city_shortcuts
@edition_shortcuts
@click.pass_context
def tickets(ctx, event_id, city=None, edition_id=None):
    """Read the published registration status, ticket tiers and registration link.

    EVENT_ID is an event ID or a city (london, san-francisco). Omit it in a terminal to pick one.
    --london-2027 (or --london-2026, --sf-2027) picks that edition. Live availability is
    confirmed only on the registration page.
    """
    from .interactive import require_event_id

    event_id = edition_id or event_or_city(ctx, event_id, city)
    dispatch(ctx, dict(operation="tickets", event_id=require_event_id(ctx, event_id)))


@main.command("a2a-talks")
@click.option("--topic", help="Only videos with this discipline tag, for example memory.")
@click.pass_context
def a2a_talks(ctx, topic):
    """List the Agent-to-Agent (A2A) Talks: AI-generated videos, not conference talks."""
    dispatch(ctx, dict(operation="a2a-talks", topic=topic))


@main.command()
@click.option("--event", "event_id", help="Only recordings from this event ID.")
@click.option("--city", help="Only recordings from London or San Francisco.")
@city_shortcuts
@click.pass_context
def recordings(ctx, event_id, city):
    """Find published recordings."""
    dispatch(ctx, dict(operation="recordings", event_id=event_id, city=city))


@main.command()
@click.argument("query")
@click.option("--event", "event_id", help="Only search this event ID.")
@click.option("--city", help="Only search London or San Francisco.")
@click.pass_context
def search(ctx, query, event_id, city):
    """Search public sources without model calls.

    QUERY is the text to find in published talks, speakers, FAQ, themes and site pages.
    """
    dispatch(ctx, dict(operation="search", query=query, event_id=event_id, city=city))


@main.command()
@click.argument("query")
@click.option("--event", "event_id", help="Only answer from this event ID.")
@click.option(
    "--engine",
    type=click.Choice(["lookup", "auto", "standard", "rlm"]),
    default="lookup",
    show_default=True,
    help="lookup needs no model; standard and rlm need a server-side enabled model.",
)
@click.pass_context
def ask(ctx, query, event_id, engine):
    """Find attributed excerpts, or explicitly request an enabled model engine.

    QUERY is a plain question, for example "When is the next London conference?".
    """
    dispatch(ctx, dict(operation="ask", query=query, event_id=event_id, engine=engine))


@main.command()
@click.argument("event_id", required=False)
@edition_shortcuts
@click.pass_context
def participate(ctx, event_id=None, edition_id=None):
    """Find organizer contact and guidance for talk/event ideas.

    EVENT_ID is optional; --london-2027 adds that edition's speaking policy.
    """
    dispatch(ctx, dict(operation="participate", event_id=edition_id or event_id))


def city_choice(ctx, param, value):
    if value is None:
        return None
    named = canonical_city(value)
    if named not in {"London", "San Francisco"}:
        raise click.BadParameter("choose London or San Francisco (or london, san-francisco, sf)")
    return named


@main.command()
@click.option("--city", callback=city_choice, help="London or San Francisco.")
@city_shortcuts
@click.pass_context
def discover(ctx, city):
    """Find AgentEng London/San Francisco events and agent connection details."""
    dispatch(ctx, dict(operation="discover", city=city))


@main.command()
@click.option("--chair", "section", flag_value="chair", help="Only the conference chair.")
@click.option(
    "--organiser", "--organizer", "section", flag_value="organiser", help="Only the organiser."
)
@click.option("--connect", "section", flag_value="connect", help="Only how to connect agents.")
@edition_shortcuts
@click.pass_context
def about(ctx, section, edition_id=None):
    """What Agent Engineering is, who runs it, and how to connect your agent.

    --london-2027 (or --london-2026, --sf-2027) reads that edition's overview instead,
    the same answer as `agenteng event agenteng-london-2027`.
    """
    if edition_id and not section:
        dispatch(ctx, dict(operation="event", event_id=edition_id))
        return
    dispatch(ctx, dict(operation="about", section=section))


@main.command("whoami", hidden=True)
@click.option("--chair", is_flag=True, help="Show the conference chair (website wording).")
@click.pass_context
def whoami(ctx, chair):
    """Website wording for `agenteng about --chair`."""
    ctx.invoke(about, section="chair")


@main.command()
@click.argument("section", required=False)
@click.option("--list", "list_sections", is_flag=True, help="List the day guide sections.")
@click.option(
    "--section",
    "section_option",
    metavar="SECTION",
    help="Show one section, same as the SECTION argument.",
)
@click.option("--event", "event_id", help="Event ID; the guide is published for London only.")
@city_shortcuts
@click.pass_context
def guide(ctx, section, list_sections, section_option, event_id, city=None):
    """The published day guide: arriving, getting here, registration, Q&A and help.

    SECTION is optional, for example arriving, getting-here, registration, qna, help or
    facts. Omit it for the whole guide; use --list to see every section.
    """
    picked = "list" if list_sections else (section_option or section)
    if picked:
        picked = picked.strip().casefold().replace(" ", "-").replace("&", "")
    dispatch(ctx, dict(operation="guide", section=picked or None, event_id=event_id, city=city))


@main.command()
@click.argument("section", required=False, type=click.Choice(["manifesto", "mindset", "reading"]))
@click.pass_context
def hq(ctx, section):
    """Agent Engineering HQ: the manifesto, the mindset and further reading.

    SECTION is optional: manifesto, mindset or reading. Omit it for all three.
    """
    dispatch(ctx, dict(operation="hq", section=section))


@main.command()
@click.option("--event", "event_id", help="Event ID or city; defaults to the London conference.")
@click.option(
    "--size",
    type=click.Choice(["4", "5"]),
    default="5",
    show_default=True,
    help="Grid size: 5x5 with a free centre, or 4x4.",
)
@click.option(
    "--seed", type=click.IntRange(0, 2**53), help="Same seed, same card. Printed on every card."
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["text", "svg", "html", "json"]),
    help="Printable text, SVG or HTML. Default: a card in the terminal, JSON when piped.",
)
@click.option("--output", type=click.Path(dir_okay=False), help="Write the card to a file.")
@click.option("--play", is_flag=True, help="Mark squares as you hear them (terminal only).")
@city_shortcuts
@click.pass_context
def bingo(ctx, event_id, size, seed, output_format, output, play, city=None):
    """Talk bingo from published talk terms. Local only; nothing is sent."""
    event_id = event_or_city(ctx, event_id, city)
    if output and not output_format:
        suffix = Path(output).suffix.lower()
        output_format = {".svg": "svg", ".html": "html", ".htm": "html"}.get(suffix, "text")
    payload = dict(
        operation="bingo",
        event_id=event_id,
        size=int(size),
        seed=seed,
        format=output_format or "json",
    )
    if play:
        if not interactive_allowed(ctx):
            raise click.ClickException(
                "--play needs a terminal; use --format text to print a card."
            )
        result = dispatch(ctx, {**payload, "format": "json"}, quiet=True)
        if result.status != "ok":
            dispatch(ctx, payload)
            return
        from .render import play_bingo

        play_bingo(result)
        return
    result = dispatch(ctx, payload, output)
    if output and result.artifact:
        click.echo(f"Wrote {output}", err=True)


@main.command("conferences", hidden=True)
@click.option("--upcoming", "--next", is_flag=True, hidden=True)
@click.option("--past", is_flag=True, hidden=True)
@click.pass_context
def conferences_shortcut(ctx, upcoming=False, past=False):
    """Website wording for `agenteng events --upcoming` / `agenteng discover`."""
    if upcoming or past:
        dispatch(ctx, dict(operation="events", upcoming=upcoming, past=past))
    else:
        dispatch(ctx, dict(operation="discover"))


@main.command("conference", hidden=True)
@click.option("--overview", is_flag=True, hidden=True)
@edition_shortcuts
@click.pass_context
def conference_shortcut(ctx, overview=False, edition_id=None):
    """Website wording for `agenteng event agenteng-london-2027`."""
    dispatch(ctx, dict(operation="event", event_id=edition_id or "agenteng-london-2027"))


@main.command("edition", hidden=True)
@click.option("--builders", is_flag=True, hidden=True)
@click.pass_context
def edition_shortcut(ctx, builders=False):
    """Website wording for London 2027 Builders Edition."""
    dispatch(ctx, dict(operation="event", event_id="agenteng-london-2027"))


@main.command("format", hidden=True)
@edition_shortcuts
@click.pass_context
def format_shortcut(ctx, edition_id=None):
    """Website wording for conference format lookup."""
    dispatch(ctx, dict(operation="event", event_id=edition_id or "agenteng-london-2027"))


@main.command("register", hidden=True)
@edition_shortcuts
@click.option("--early", is_flag=True, hidden=True)
@click.pass_context
def register_shortcut(ctx, edition_id=None, early=False):
    """Website wording for `agenteng tickets agenteng-london-2027`."""
    dispatch(ctx, dict(operation="tickets", event_id=edition_id or "agenteng-london-2027"))


@main.command("partner", hidden=True)
@edition_shortcuts
@click.option("--events", "all_events", is_flag=True, hidden=True)
@click.pass_context
def partner_shortcut(ctx, edition_id=None, all_events=False):
    """Website wording for `agenteng sponsors`."""
    dispatch(ctx, dict(operation="sponsors"))


@main.command()
@click.argument(
    "client",
    required=False,
    type=click.Choice(
        [
            "all",
            "a2a",
            "mcp",
            "acp",
            "cli",
            "codex",
            "claude-code",
            "cursor",
            "windsurf",
            "vscode",
            "gemini-cli",
            "opencode",
            "cline",
            "generic",
        ]
    ),
)
@click.option(
    "--transport",
    type=click.Choice(["stdio", "http"]),
    default="stdio",
    show_default=True,
    help="stdio runs agenteng mcp locally; http uses the hosted MCP server.",
)
@click.option(
    "--url",
    default=Settings.public_url,
    show_default=True,
    help="Hosted server base URL for A2A or HTTP MCP.",
)
@click.option("--protocol", "protocol_flag", hidden=True)
@click.option("--sf-2027", "sf_flag", is_flag=True, hidden=True)
def connect(client, transport, url, protocol_flag=None, sf_flag=False):
    """Print A2A, MCP, ACP or CLI setup instructions without changing client configuration.

    CLIENT is all, a2a, mcp, acp, cli, codex, claude-code, cursor, windsurf, vscode, gemini-cli, opencode, cline or generic. Output is plain text.
    """
    picked = client or protocol_flag or ("all" if sf_flag else None)
    if not picked:
        raise click.UsageError(
            "Choose a client: all, a2a, mcp, acp, cli, codex, claude-code, cursor, windsurf, vscode, gemini-cli, opencode, cline or generic."
        )
    try:
        click.echo(connection(picked, transport, url))
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


@main.command("code")
@click.argument("prompt", nargs=-1)
@click.option(
    "--agent", "agent_name", help="Agent to launch (see --list). Default: first installed."
)
@click.option(
    "--agent-command", help="Custom ACP agent command line, for example 'my-agent --acp'."
)
@click.option(
    "--list", "list_agents", is_flag=True, help="Show known ACP agents and which are on PATH."
)
@click.option(
    "--cwd",
    type=click.Path(exists=True, file_okay=False, resolve_path=True),
    help="Working directory for the agent session (default: current directory).",
)
@click.option(
    "--context",
    "context_ids",
    multiple=True,
    help="Attach a talk, event, speaker or tool:ID record to the prompt. Repeatable.",
)
@click.option("--no-mcp", is_flag=True, help="Do not attach the AgentEng MCP server.")
@click.option("--npx", is_flag=True, help="Launch a missing npm-distributed agent through npx.")
@click.option("--show-thoughts", is_flag=True, help="Show the agent's thought chunks.")
@click.option(
    "--allow-always-option",
    is_flag=True,
    help="Also offer the agent's 'allow always' choice in permission prompts (hidden by default).",
)
@click.option(
    "--chat",
    "chat_flag",
    is_flag=True,
    help="Keep one session open for several turns (default with no PROMPT in a terminal).",
)
@click.option("--json", "json_events", is_flag=True, help="Stream newline-delimited JSON events.")
@click.pass_context
def code(
    ctx,
    prompt,
    agent_name,
    agent_command,
    list_agents,
    cwd,
    context_ids,
    no_mcp,
    npx,
    show_thoughts,
    allow_always_option,
    chat_flag,
    json_events,
):
    """Experimental: drive an ACP coding agent with AgentEng context (install [acp]).

    Spawns the agent over the Agent Client Protocol, attaches the AgentEng MCP
    server and streams its reply. Every permission request is asked in the
    terminal; without a terminal it is rejected. Nothing is auto-approved.

    With no PROMPT in a terminal (or with --chat) it opens a chat on one session:
    /help, /context ID, /agent, /exit or Ctrl-D. Ctrl-C cancels the current turn.
    With --chat and piped stdin, each line is one turn.

    PROMPT is optional free text for one turn.

    Example: agenteng code --agent claude "scaffold a demo of talk agenteng-london-2026-14"
    """
    from .acp_agents import AGENTS, REGISTRY_URL
    from .output import use_json

    as_json = json_events or use_json(ctx)
    if list_agents:
        rows = [spec.as_dict() for spec in AGENTS]
        if as_json:
            click.echo(json.dumps({"registry": REGISTRY_URL, "agents": rows}, indent=2))
        else:
            from .render import render_acp_agents

            render_acp_agents(rows, REGISTRY_URL)
        return
    text = " ".join(prompt).strip()
    interactive = stdin_is_tty()
    # Chat: --chat, or no prompt in a terminal. Piped stdin with --chat means one turn per line.
    chat = chat_flag or (not text and interactive and not as_json)
    if not chat and not text and not interactive:
        text = click.get_text_stream("stdin").read().strip()
    if not chat and not text:
        raise click.UsageError(
            'Give a prompt, for example: agenteng code "explain talk agenteng-london-2026-2", '
            "or run agenteng code in a terminal (or with --chat) to chat."
        )
    argv = resolve_agent_argv(agent_name, agent_command, npx)
    run_code(
        ctx,
        argv,
        text,
        chat=chat,
        cwd=cwd,
        context_ids=list(context_ids),
        no_mcp=no_mcp,
        show_thoughts=show_thoughts,
        allow_always=allow_always_option,
        as_json=as_json,
    )


def resolve_agent_argv(agent_name=None, agent_command=None, npx=False) -> list[str]:
    """Command line for --agent / --agent-command / the first installed agent."""
    import shlex
    import shutil

    from .acp_agents import default_agent, find_agent

    try:
        if agent_command:
            argv = shlex.split(agent_command)
            if not argv:
                raise LookupError("--agent-command is empty.")
            argv[0] = shutil.which(argv[0]) or argv[0]
            return argv
        spec = find_agent(agent_name) if agent_name else default_agent()
        return spec.argv(npx=npx)
    except LookupError as exc:
        raise click.ClickException(str(exc)) from exc


def run_code(
    ctx,
    argv: list[str],
    text: str,
    *,
    chat: bool,
    cwd: str | None = None,
    context_ids: list[str] | None = None,
    no_mcp: bool = False,
    show_thoughts: bool = False,
    allow_always: bool = False,
    as_json: bool = False,
) -> None:
    """Single-shot turn or chat loop on one ACP session (shared by agenteng code and the menu)."""
    try:
        from . import acp_client
    except ImportError as exc:
        raise click.ClickException("Install agenteng[acp] for agenteng code.") from exc

    global_args = []
    if ctx.obj.get("remote"):
        global_args += ["--remote", ctx.obj["remote"]]
    if ctx.obj.get("catalogue"):
        global_args += ["--catalogue", str(Path(ctx.obj["catalogue"]).resolve())]

    sink = acp_client.JsonSink() if as_json else acp_client.RichSink(show_thoughts=show_thoughts)
    mcp_servers = []
    if not no_mcp:
        if acp_client.mcp_available():
            mcp_servers.append(acp_client.mcp_server_config(global_args))
        else:
            sink.emit(
                "warning",
                message="The mcp package is missing, so AgentEng tools are not attached. "
                "Install agenteng[acp] (includes mcp) to attach them.",
            )
    service = None if ctx.obj.get("remote") else local_service(ctx)
    records = []
    if service is not None:
        records = acp_client.context_records(service, text, list(context_ids or []))
    interactive = stdin_is_tty()
    if not interactive:
        prompter = None
    elif as_json:
        prompter = acp_client.terminal_prompter(err=True, async_input=True)
    else:
        prompter = acp_client.terminal_prompter(sink.console, sink=sink, async_input=True)
    session = acp_client.AgentSession(
        argv,
        cwd=cwd or os.getcwd(),
        sink=sink,
        prompter=prompter,
        mcp_servers=mcp_servers,
        context_ids=[f"{r['kind']}:{r['id']}" for r in records],
        allow_always=allow_always,
    )

    async def go() -> str:
        async with session:
            if not chat:
                blocks = acp_client.build_prompt(text, records, mcp_attached=bool(mcp_servers))
                return await session.turn(blocks, handle_sigint=True)
            if interactive and not as_json:
                info = session.agent_info.get("agent_info") or {}
                label = info.get("title") or info.get("name") or Path(argv[0]).name
                sink.emit(
                    "info", message="Chat started. /help for commands, /exit or Ctrl-D to end."
                )
                reader = acp_client.tty_reader(label)
            else:
                reader = acp_client.line_reader()
            return await acp_client.run_chat(
                session,
                reader,
                service=service,
                mcp_attached=bool(mcp_servers),
                first_prompt=text,
                records=records,
            )

    try:
        stop_reason = asyncio.run(go())
    except acp_client.AgentError as exc:
        if as_json:
            sink.emit("error", message=str(exc))
            ctx.exit(1)
        raise click.ClickException(str(exc)) from exc
    except KeyboardInterrupt:
        ctx.exit(130)
    if chat:
        if not as_json:
            sink.emit("info", message=f"Chat ended after {session.turns} turn(s).")
        return
    if stop_reason == "cancelled":
        ctx.exit(130)
    if stop_reason not in ("end_turn", "max_tokens", "max_turn_requests"):
        ctx.exit(1)


@main.command("query")
@click.argument("payload")
@click.pass_context
def raw_query(ctx, payload):
    """Execute the same JSON request accepted by MCP and A2A.

    PAYLOAD is one Request JSON object, for example '{"operation":"events"}'.
    """
    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise click.ClickException("Payload must be JSON.") from exc
    dispatch(ctx, parsed)


@main.command()
@click.option("--host", default="127.0.0.1", show_default=True, help="Address to listen on.")
@click.option(
    "--port",
    default=8000,
    type=click.IntRange(1, 65535),
    show_default=True,
    help="Port to listen on.",
)
@click.option(
    "--access-log/--no-access-log",
    default=False,
    show_default=True,
    help="Per-request access lines (client address, path, status). Off: the host's own "
    "request log is enough, and AgentEng adds none.",
)
def serve(host, port, access_log):
    """Run the combined HTTP, MCP and A2A server (install [server])."""
    try:
        import uvicorn

        from .server import create_app
    except ImportError as exc:
        raise click.ClickException("Install agenteng[server] for hosted transports.") from exc
    uvicorn.run(create_app(), host=host, port=port, access_log=access_log)


@main.command("mcp")
@click.pass_context
def mcp_stdio(ctx):
    """Run one-tool MCP over stdio (install [mcp])."""
    try:
        from .mcp import create_mcp
    except ImportError as exc:
        raise click.ClickException("Install agenteng[mcp] for MCP.") from exc
    if ctx.obj["remote"]:
        from .remote import RemoteService

        service = RemoteService(ctx.obj["remote"])
    else:
        from dataclasses import replace

        settings = Settings.from_env()
        if ctx.obj["catalogue"]:
            settings = replace(settings, catalogue_path=ctx.obj["catalogue"])
        service = Service(settings)
    create_mcp(service, stdio=True).run(transport="stdio")


@main.command("acp")
@click.option(
    "--coding",
    is_flag=True,
    help="Enable the local single-tool Python coding agent (requires [coding] and a local LLM API key).",
)
@click.option(
    "--mode",
    type=click.Choice(["auto", "strict", "read-only"]),
    default="auto",
    show_default=True,
    help="Permission policy for --coding mode (auto prompts only for dangerous actions).",
)
@click.pass_context
def acp_stdio(ctx, coding, mode):
    """Run ACP 1.1 agent over stdio for Zed, JetBrains, VS Code and ACP editors (install [acp])."""
    try:
        from .acp_server import run_acp_stdio
    except ImportError as exc:
        raise click.ClickException("Install agenteng[acp] for ACP.") from exc
    from dataclasses import replace

    settings = Settings.from_env()
    if ctx.obj["catalogue"]:
        settings = replace(settings, catalogue_path=ctx.obj["catalogue"])
    service = Service(settings)
    asyncio.run(run_acp_stdio(service, coding=coding, mode=mode))


EXIT_CODES = {
    "0": "Success. Lists with no matches also exit 0 (Result status not_found, empty data).",
    "1": "The answer is unavailable or an error, or the command failed.",
    "2": "Usage error: unknown command or option, invalid value, missing argument.",
    "3": "Not found: unknown ID or no single match (Result status not_found). Was 1 in 0.0.43 and earlier.",
    "130": "Interrupted (Ctrl-C) or a cancelled coding turn.",
}
ENVIRONMENT = {
    "AGENTENG_OUTPUT": "json forces Result JSON; text keeps cards on a terminal even in an agent shell.",
    "AGENTENG_NO_INPUT": "1 never opens menus or pickers (same as --no-input).",
    "AGENTENG_AGENT": "1 marks an agent shell; 0 ignores the agent variables below.",
    "AI_AGENT, CLAUDECODE, CURSOR_AGENT, GEMINI_CLI, CODEX_SANDBOX, OPENCODE, COPILOT_CLI, "
    "ANTIGRAVITY_AGENT": "Set by AI coding agents: Result JSON, JSON errors and no prompts.",
    "AGENTENG_PUBLIC_URL": "Public origin used by `verify a2a` with no target and by `serve`.",
    "AGENTENG_OPERATOR_TOKEN": "Optional bearer token sent with --remote.",
    "NO_COLOR": "Disables colour in terminal cards.",
}


def _param_spec(param: click.Parameter) -> dict:
    spec: dict = {"name": param.name, "kind": param.param_type_name}
    if isinstance(param, click.Option):
        spec["flags"] = [*param.opts, *param.secondary_opts]
        spec["is_flag"] = bool(param.is_flag)
        if param.help:
            spec["help"] = param.help
    else:
        spec["required"] = bool(param.required)
        spec["nargs"] = param.nargs
    if isinstance(param.type, click.Choice):
        spec["choices"] = list(param.type.choices)
    elif not (isinstance(param, click.Option) and param.is_flag):
        spec["type"] = param.type.name
    if param.multiple:
        spec["multiple"] = True
    default = param.default
    if isinstance(default, (str, int, float)) and not isinstance(default, bool) and default != "":
        spec["default"] = default
    return spec


def _command_spec(name: str, command: click.Command) -> dict:
    params = [
        p
        for p in command.params
        if not getattr(p, "hidden", False) and p.name not in {"help"} and p.expose_value
    ]
    spec = {
        "name": name,
        "summary": command.get_short_help_str(limit=200),
        "arguments": [_param_spec(p) for p in params if isinstance(p, click.Argument)],
        "options": [_param_spec(p) for p in params if isinstance(p, click.Option)],
    }
    if isinstance(command, click.Group):
        spec["subcommands"] = [
            _command_spec(f"{name} {sub}", c)
            for sub, c in sorted(command.commands.items())
            if not c.hidden
        ]
    return spec


@main.command()
@click.option("--schema", is_flag=True, help="Include the Result and Request JSON Schemas.")
@click.pass_context
def capabilities(ctx, schema):
    """Machine-readable description of every command, option, exit code and output contract.

    Always prints JSON. Agents can read this once instead of parsing --help text.
    """
    root = ctx.find_root().command
    payload = {
        "name": "agenteng",
        "version": __version__,
        "output": {
            "default": "Result JSON when stdout is not a terminal, with --json (before or "
            "after the command), AGENTENG_OUTPUT=json, or in an AI agent shell; cards otherwise.",
            "result_fields": list(Result.model_fields),
            "fields_option": "--fields answer,data keeps only those top-level fields.",
            "errors": "With --json, AGENTENG_OUTPUT=json or an agent shell, errors are one JSON "
            "object on stderr: {status, error: {code, message, exit_code, hint, command}}.",
            "stdout": "Data only. Diagnostics and errors go to stderr.",
        },
        "interaction": "No prompts when stdin or stdout is not a terminal, with --no-input, "
        "AGENTENG_NO_INPUT=1, --json or in an agent shell. Commands are read-only.",
        "pagination": "tools takes --limit and --offset; data.next_offset is null on the last "
        "page. Listing commands take --limit.",
        "exit_codes": EXIT_CODES,
        "environment": ENVIRONMENT,
        "global_options": [
            _param_spec(p)
            for p in root.params
            if isinstance(p, click.Option) and not p.hidden and p.name not in {"help", "version"}
        ],
        "commands": [
            _command_spec(name, command)
            for name, command in sorted(root.commands.items())
            if not command.hidden
        ],
        "protocols": {
            "mcp": "agenteng mcp (stdio) or https://mcp.agentengineering.world (Streamable HTTP)",
            "a2a": "https://a2a.agentengineering.world/.well-known/agent-card.json",
            "acp": "agenteng acp (stdio) or https://acp.agentengineering.world",
            "http": "POST /v1/query with the Request JSON used by `agenteng query`",
        },
        "docs": "https://superagenticai.github.io/agenteng/AGENT-CLI/",
    }
    if schema:
        payload["schemas"] = {
            "Result": Result.model_json_schema(),
            "Request": Request.model_json_schema(),
        }
    click.echo(json.dumps(payload, indent=2, ensure_ascii=False))


def _set_local_json(ctx, _param, value):
    if value:
        ctx.ensure_object(dict)
        ctx.obj["as_json"] = True
    return value


def _set_local_fields(ctx, _param, value):
    if value:
        ctx.ensure_object(dict)
        ctx.obj["fields"] = parse_fields(value)
        ctx.obj["as_json"] = True
    return value


def _add_agent_options(command: click.Command) -> None:
    """`agenteng events --json` works like `agenteng --json events` (and --fields)."""
    names = {opt for p in command.params for opt in getattr(p, "opts", [])}
    if "--json" not in names:
        command.params.append(
            click.Option(
                ["--json", "local_json"],
                is_flag=True,
                expose_value=False,
                callback=_set_local_json,
                help="Print Result JSON (same as agenteng --json).",
            )
        )
    if "--fields" not in names:
        command.params.append(
            click.Option(
                ["--fields", "local_fields"],
                expose_value=False,
                callback=_set_local_fields,
                help="Only these top-level Result fields, comma-separated (implies --json).",
            )
        )
    if isinstance(command, click.Group):
        for sub in command.commands.values():
            _add_agent_options(sub)


for _command in main.commands.values():
    if _command.name not in {"serve", "mcp", "acp", "code", "capabilities"}:
        _add_agent_options(_command)


if __name__ == "__main__":
    main()
