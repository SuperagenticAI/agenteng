# Using agenteng from an AI agent

`agenteng` is built to be called by coding agents and scripts as well as by
people. Every lookup is read-only, nothing prompts when no person is at a
terminal, and the output is one stable JSON object.

## Getting JSON

Commands print Result JSON when any of these is true:

- stdout is not a terminal (piped or captured, which is how agents run commands);
- `--json` is given, before or after the command: `agenteng --json events` or `agenteng events --json`;
- `AGENTENG_OUTPUT=json` is set;
- the shell belongs to an AI coding agent: `AI_AGENT` (the proposed cross-vendor
  variable), `CLAUDECODE`, `CURSOR_AGENT`, `GEMINI_CLI`, `CODEX_SANDBOX`,
  `OPENCODE`, `COPILOT_CLI` or `ANTIGRAVITY_AGENT`. `AGENTENG_AGENT=1` marks an
  agent shell yourself and `AGENTENG_AGENT=0` ignores these variables.

`AGENTENG_OUTPUT=text` keeps the human cards on a terminal even in an agent shell.

The Result JSON is the same object that MCP, A2A and `POST /v1/query` return:
`status`, `answer`, `data`, `sources`, `catalogue_version`, `evaluated_at`,
`published_at`, `stale`, `engine`, `usage` and `artifact`. Data goes to stdout
only; diagnostics and errors go to stderr. Colour and menus never appear when
stdout is not a terminal.

## Smaller answers

`--fields answer,data` keeps only the named top-level fields, so an agent that
only needs the answer text does not read sources and metadata:

```sh
agenteng tickets --london-2027 --fields answer
```

`tools` pages with `--limit` and `--offset`; `data.next_offset` is `null` on the
last page. Other listing commands accept `--limit`.

## Discovering the CLI

`agenteng capabilities` always prints JSON that describes every visible command
and subcommand, its arguments, options and choices, the global options, exit
codes, environment variables, the output and error contract, pagination and the
protocol endpoints. `agenteng capabilities --schema` adds the JSON Schemas of
`Result` and `Request`. An agent can read it once instead of parsing help text.

```sh
agenteng capabilities | jq '.commands[].name'
```

## Errors and exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success. A list with no matches also exits `0`; its Result `status` is `not_found` with empty `data`. |
| `1` | The answer is unavailable or an error, or the command failed. |
| `2` | Usage error: unknown command or option, invalid value, missing argument. |
| `3` | Not found: an unknown ID or no single match (Result `status` `not_found`). In 0.0.43 and earlier this was `1`. |
| `130` | Interrupted, or a cancelled coding turn. |

When JSON output was requested (`--json`, `AGENTENG_OUTPUT=json` or an agent
shell), a usage or command error is one JSON object on stderr, and the exit code
is unchanged:

```json
{"status": "error", "error": {"code": "usage_error", "message": "No such command 'nosuch'.", "exit_code": 2, "hint": "Run `agenteng capabilities` to list commands and options.", "command": "agenteng"}}
```

Without JSON requested, errors stay the usual plain text on stderr.

## No prompts

Menus and event pickers open only for a person at a terminal. They never open
when stdin or stdout is not a terminal, with `--no-input`, with
`AGENTENG_NO_INPUT=1`, with `--json`, or in an agent shell. A command that needs
an event ID then fails with a message that says how to pass one.

## Website edition flags

The conference website writes edition flags, and the CLI accepts them:
`agenteng venue --london-2027`, `agenteng tickets --london-2027`,
`agenteng about --london-2027`, `agenteng participate --london-2027` and
`agenteng verify a2a` (no target checks the public AgentEng A2A agent).
`tickets` shows the published London 2027 tiers and the registration link; live
availability is confirmed only on the registration page.

## Factory and decision commands

`agenteng decision system1`, `decision system2` and `decision route` are
deterministic and make no model calls; `decision route --confidence 0.65`
returns the chosen mode in `data.decision.mode`. `agenteng factory init DIR`
writes files only into DIR and refuses to overwrite without `--force`; with no
DIR it is a dry run. `factory up`, `status` and `logs` read and update local
files only, start no processes and refuse `--remote`. A missing `factory.yaml`
gives `status` `not_found` and exits `3`.
