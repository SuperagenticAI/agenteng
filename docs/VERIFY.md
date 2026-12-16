# Verification Engineering

Status: proposed for 2027. Shipping needs Shashi's direct approval (feature freeze).

Verification Engineering is designing the evidence that an agent system does what it claims, before and after release: deterministic checks, held-out evaluations, reliability across repeated runs, safety and permission boundaries, cost and latency budgets, and a recorded human release decision.

## Principles

1. Check deterministically what can be checked deterministically.
2. Report a profile, not a single score.
3. The party proposing a change does not grade it.
4. Measure reliability across repeated runs.
5. Record who decided and how to roll back.

## Commands

| Command | What it does |
| --- | --- |
| `agenteng verify` | What Verification Engineering is, its principles and the verify commands. |
| `agenteng verify checklist` | Production-readiness checklist for an agent system, by area. |
| `agenteng verify gates` | Release gates: which checks block a release and which only advise. |
| `agenteng verify plan GOAL` | A verification plan template for one agent goal. |
| `agenteng verify a2a URL_OR_FILE` | Read-only check of a public A2A agent card (local CLI only). |

The discipline also appears in `agenteng disciplines` and `agenteng learn verification`. `agenteng tools --discipline verification` returns no listings and points at `agenteng tools --discipline eval`, because the directory has evaluation tools but none tagged for this discipline.

Full options are in [COMMANDS.md](COMMANDS.md#verification-engineering).

## Design rules

- **Small and honest.** Five commands. Each one works offline except the agent card fetch.
- **Deterministic.** Checklist, gates and plans are static content. The same goal always gives the same plan. No model calls.
- **No invented numbers.** Floors, budgets and the number of repeated runs are for each team to set from its own evidence. agenteng publishes no benchmark or productivity figures.
- **Vendor-neutral.** No product is recommended. References are public specifications and papers, credited only for the idea they contribute.
- **Same surfaces as other operations.** `{"operation":"verify","section":...}` works over the CLI, REST `/v1/query`, MCP and A2A (skill `agenteng-verify`), with rich and JSON output.

## Agent card check safety

`agenteng verify a2a` is the only command that touches the network, and only from the local CLI:

- one HTTPS GET (plain HTTP only for localhost); a bare origin means `/.well-known/agent-card.json`;
- no credentials, cookies or auth headers; URLs with user info are refused;
- no redirects followed (the target host is reported instead), 10 second timeout, 256 KiB cap;
- nothing written to disk, logged or sent anywhere else;
- the hosted service never fetches on a caller's behalf: over REST, MCP and A2A the `a2a` section returns `unavailable` with the CLI command. This keeps the hosted MCP tool closed-world and avoids server-side request forgery.

A local JSON file can be checked instead of a URL, which is how CI tests the validator.

## Curated discipline

The conference site now lists Verification Engineering (title, short name and description) but not its principles. `scripts/curated/verification-engineering.json` is layered on the website export by `scripts/export-website.mjs`, hashed into `source_hash`, and inserted before Decision Engineering. If the site publishes the same entry the exporter prints a note to retire the override; if the site text differs, the site text wins and the differing fields are printed. The discipline has no `origin` credit, because there is no single public source to credit.

## References

| Reference | Used for |
| --- | --- |
| [A2A protocol specification](https://a2a-protocol.org/latest/specification/) | Agent card fields checked by `agenteng verify a2a`. |
| [tau-bench (arXiv 2406.12045)](https://arxiv.org/abs/2406.12045) | The pass^k idea: success on all k repeated runs of a task. |
| [OWASP Top 10 for LLM Applications](https://genai.owasp.org/llm-top-10/) | Prompt injection and excessive agency as safety gate inputs. |

Ideas common across the evaluation field also shaped the content: report results per measure rather than one aggregate; let only deterministic checks gate a release; keep model judges advisory with pinned versions; seal held-out tasks and plant canaries; record the permission grant used while measuring; write down the release decision, its owner and the rollback target.

## Not included

- `agenteng verify mcp URL`: an MCP handshake means POSTing `initialize` to a server and opening a session. It is deferred until there is a decision on whether that counts as read-only enough.
- Hosted remote checks: possible later behind an operator flag, with private-address blocking.
- Scoring or certifying agents: the commands give structure, not verdicts on someone else's system.
