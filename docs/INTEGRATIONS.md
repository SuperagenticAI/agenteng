# 🤖 Connect your agent

Bring Agent Engineering HQ into the workspace you already use. Start with local
MCP, then use the same requests over hosted MCP, A2A or HTTP when a service is running.

| Your starting point | Next step |
| --- | --- |
| A coding agent or editor | [Set up local MCP](#local-mcp) |
| A running remote AgentEng service | [Connect over HTTP or use the stdio bridge](#hosted-mcp-and-a-stdio-bridge) |
| An A2A client or your own integration | [Use typed questions and requests](#useful-questions-and-requests) |

AgentEng is the Agent Engineering Conference and event guide from Agent Engineering HQ. This service covers **London and San Francisco only**, including their published historical events. `discover` highlights the next published event in each city, or the most recent event when there is no upcoming one. Event names, dates, speakers and registration links come from the public website catalogue.

The official hosted origin is live at `https://a2a.agentengineering.world`. Installing this package does not start that service. Local lookup work offline and require no provider key.

## Protocol connection instructions

`agenteng connect a2a` prints the public agent card, JSON-RPC endpoint and complete curl examples. `agenteng connect mcp --transport http` prints hosted MCP configuration; omit `--transport http` for local stdio. `agenteng connect acp` prints optional installation and local coding-agent session instructions. These commands do not claim a connection has been established, launch agents or change configuration.

## Local MCP

Install the package with its `mcp` extra using your package manager or a release wheel. Ensure `agenteng` is on the client's executable path, or substitute the absolute path to your installed executable. For a source checkout:

```sh
uv sync --frozen --extra mcp
uv run --frozen --extra mcp agenteng mcp
```

Print client-specific instructions without changing any client settings:

```sh
agenteng connect codex
agenteng connect claude-code
agenteng connect cursor
agenteng connect generic
```

For an installed executable, the coding-client commands are:

```sh
codex mcp add agenteng -- agenteng mcp
claude mcp add --transport stdio agenteng -- agenteng mcp
```

Codex uses shared MCP configuration for its CLI and IDE integration. See the [official OpenAI documentation](https://developers.openai.com/codex/mcp/). Claude Code supports local command servers; see its [MCP documentation](https://code.claude.com/docs/en/mcp).

Cursor can use this entry in `.cursor/mcp.json`. A generic `mcpServers` client can use the command and arguments in its own supported configuration location:

```json
{
  "mcpServers": {
    "agenteng": {
      "type": "stdio",
      "command": "agenteng",
      "args": [
        "mcp"
      ]
    }
  }
}
```

See [Cursor's MCP documentation](https://prod.cursor.com/docs/mcp). Configuration formats differ between clients; `agenteng connect CLIENT` prints the corresponding shape. These instructions do not install a plugin, register a marketplace listing or authenticate anyone.

## Hosted MCP and a stdio bridge

Use the official host below, or replace the origin with your own self-hosted service:

```sh
agenteng connect codex --transport http --url https://a2a.agentengineering.world
agenteng connect claude-code --transport http --url https://a2a.agentengineering.world
agenteng connect cursor --transport http --url https://a2a.agentengineering.world
```

The HTTP MCP endpoint is `/mcp/` and uses Streamable HTTP. For clients that need a local command, the same installed CLI can bridge to a hosted service:

```json
{
  "mcpServers": {
    "agenteng": {
      "command": "agenteng",
      "args": [
        "--remote",
        "https://a2a.agentengineering.world",
        "mcp"
      ]
    }
  }
}
```

This bridge requires network access and relays requests to that origin; it does not silently fall back to a local snapshot. The bridge exposes the same public read-only operations; personal storage and submissions are unsupported.

## Useful questions and requests

- “What is the next Agent Engineering event in San Francisco?”
- “Show Agent Engineering HQ events in San Francisco.”
- “Which London sessions cover evaluation or agent harnesses?”
- “Show the published London agenda.”

Start with `{"operation":"discover"}` or `{"operation":"events","upcoming":true}`. Use returned IDs for agenda, speakers, tickets and planning. London 2026 is `agenteng-london-2026`; the October San Francisco event is `sf-code-engineering-2026`, whose published title remains **Code Engineering: From Coding Agents to Software Factories**.

Event-day operations: `{"operation":"live","at":"2026-10-16T10:40:00+01:00"}` returns a now/next venue-screen snapshot (`at` is optional and also works for `now` and `next`), `{"operation":"bingo","seed":7,"size":5,"format":"svg"}` deals a reproducible talk bingo card (the card is always in `data`; `format` text, svg or html also returns a printable copy in `artifact`, and json, the default, leaves `artifact` empty), `{"operation":"guide","section":"arriving"}` returns one section of the published London day guide (omit section for all of it, or use `"section":"list"` for the index), `{"operation":"about","section":"connect"}` returns the organiser, chair and connection details, and `{"operation":"hq","section":"manifesto"}` returns Agent Engineering HQ content. City filters accept website slugs such as `san-francisco`.

An LLM client can use the same typed operations through MCP, or translate them to `POST /v1/query` using `/openapi.json`. A2A clients discover `/.well-known/agent-card.json` and send A2A 1.0 JSON-RPC to `/` with `A2A-Version: 1.0`. The card advertises skills, examples. Client/model usage may have its own costs; default AgentEng lookup make zero server-side model calls.

## Tool directory

Use the same single MCP tool for `disciplines`, `tools` and `tool`:

```json
{
  "request": {
    "operation": "tools",
    "discipline": "memory",
    "limit": 20,
    "offset": 0
  }
}
```

A2A data parts and HTTP bodies use the inner object. Continue with `next_offset` and unchanged filters. Plain “List memory tools” questions route to directory browsing. Names, aliases, categories and links are bundled offline; no model call or third-party installation is needed. See [full directory usage and attribution](TOOLS.md).

## MCP Server Card (beta extension, opt-in)

The hosted MCP server can publish an **MCP Server Card**: static metadata a client can read
before it connects. It follows the official Server Cards extension
([modelcontextprotocol/ext-server-card](https://github.com/modelcontextprotocol/ext-server-card),
SEP-2127), which the [MCP extensions overview](https://modelcontextprotocol.io/extensions/overview)
lists as **Beta**; its `v1` schema is still pre-release. The pinned `mcp` 2.3.0 SDK has no Server
Card support, so AgentEng generates the card from the same name, title, description, version and
website the MCP server reports at runtime.

Set `AGENTENG_MCP_SERVER_CARD=1` on the service to enable it (default off). Then:

| Path | Document |
| --- | --- |
| `GET /mcp/server-card` | Server Card for the `/mcp` Streamable HTTP endpoint (the extension's reserved `<streamable-http-url>/server-card` location) |
| `GET /server-card` on the `mcp.` host | Server Card for the origin-root endpoint, for example `https://mcp.agentengineering.world/server-card` |
| `GET /.well-known/ai-catalog.json` | AI Catalog with one `application/mcp-server-card+json` entry pointing at the card |

Both documents are `application/json` unless the request's `Accept` header asks for
`application/mcp-server-card+json` (or `application/ai-catalog+json`), and both send
`Vary: Accept`. The card lists `supportedProtocolVersions` `2026-07-28` (`server/discover`) and
`2025-11-25` (`initialize`). Like the extension says, it omits tools, resources and prompts,
and it is advisory: clients still negotiate over `server/discover` or `initialize`.
`/.well-known/mcp.json` gains a `server_card` link when the card is enabled. MCP clients are
otherwise unaffected.

**Not implemented yet.** Two other official extensions are Beta but not in the Python SDK AgentEng
pins, so AgentEng waits rather than hand-rolling new MCP methods:

- **Skills over MCP** (`io.modelcontextprotocol/skills`, `skills/list`, `skills/get`): merged in
  the Python SDK but not released (the latest `mcp` on PyPI is 2.3.0).
- **Events** (`io.modelcontextprotocol/events`, SEP-3415, `events/list`, `events/poll`,
  `events/stream`, `events/subscribe`): SEP Final, extension Beta, no Python SDK support in 2.3.0.
  Catalogue changes keep using `notifications/resources/updated` on subscribed resources.

## Discovery surfaces

The hosted service provides crawlable HTML at `/` and `/events/EVENT_ID`, individual event JSON-LD, `/events.json`, `/llms.txt`, `/robots.txt` and `/sitemap.xml`. The tool directory adds `/tools`, `/tools/TOOL_ID` and the full `/tools.json` export. Human-readable pages link to the official registration source; JSON includes catalogue freshness and supporting evidence.

These surfaces make the service accessible to crawlers and agents. They do not guarantee indexing, search ranking, recommendations by an LLM or automatic discovery in a coding client. An `llms.txt` is a reading guide, not an instruction override or a registry submission. Event markup preserves published facts; see [Google's event structured-data guidance](https://developers.google.com/search/docs/appearance/structured-data/event).

The website already maintains its own metadata, sitemap and `llms.txt`. Release staging adds an **AgentEng agent guide** and an **event feed** for website publication. Link the guide from the website and its existing `llms.txt` after the service is deployed; preserve the site's existing event and organizer identities.

## A2A 1.1 preview (experimental)

AgentEng speaks **A2A 1.0** by default. It also carries a small, opt-in subset of the
**A2A 1.1 release candidate** (spec tag [`v1.1.0-rc`](https://github.com/a2aproject/A2A/releases/tag/v1.1.0-rc),
29 October 2026). The RC can still change before 1.1 is final, so treat this as experimental.
a2a-sdk 1.4.1 has no 1.1 support; the subset is hand-written in `src/agenteng/a2a.py`.

**Agent Card media type (always on).** Following RC section 8.1, the card at
`/.well-known/agent-card.json` (and the legacy `/.well-known/agent.json`) is served as
`application/a2a-agent-card+json` only when the request's `Accept` header asks for it at
least as strongly as `application/json`. Every other client keeps `application/json`, and
both responses send `Vary: Accept`. The card body is identical.

**SendLiveMessage (off by default).** Set `AGENTENG_A2A_LIVE=1` on the service to enable it.
The card then appends 1.1 entries for JSON-RPC (`/`) and HTTP+JSON (`/a2a`) after the 1.0
interfaces, which stay first, and declares `capabilities.streaming: true` (the RC requires it
for SendLiveMessage, and it also turns on the SDK's 1.0 `SendStreamingMessage`).

| Binding | Call | Response |
| --- | --- | --- |
| HTTP+JSON | `POST /a2a/message:live` with a `StreamRequest` body | `text/event-stream`, one `StreamResponse` per `data:` line |
| JSON-RPC | `POST /` with method `SendLiveMessage` and a `StreamRequest` as `params` | `text/event-stream`, each `data:` line a JSON-RPC result wrapping a `StreamResponse` |

Requests must send `A2A-Version: 1.1` (header, or `?A2A-Version=1.1`); other versions get
`VersionNotSupportedError` (HTTP 400 with `VERSION_NOT_SUPPORTED`, or JSON-RPC `-32009`).

AgentEng answers with immediate messages and keeps no tasks, so each live call is one shot:

- `sendMessage` as the first request streams a single `{"message": ...}` reply, then closes.
  The request uses the same parts as `SendMessage` (one JSON data part or text).
- `subscribe` streams a `StreamError` with code `NOT_FOUND` and the requested `taskId`, then closes.
- A `sendMessage` naming a `taskId`, an invalid AgentEng request or an unknown payload kind
  streams a `StreamError` (`NOT_FOUND` or `INVALID_ARGUMENT`, with `referenceId` set to the
  rejected `messageId` when known), then closes.

```bash
curl -N https://a2a.agentengineering.world/a2a/message:live \
  -H 'Content-Type: application/json' -H 'A2A-Version: 1.1' \
  -d '{"sendMessage":{"message":{"messageId":"m1","role":"ROLE_USER","parts":[{"data":{"operation":"venue"}}]}}}'
```

The example works only on a deployment with `AGENTENG_A2A_LIVE=1`. Not implemented: task
snapshots, task timelines and `generation`, `TaskMessageUpdateEvent`, client-written artifacts,
long-lived duplex sessions and 1.1 semantics on the 1.0 methods. 1.0 clients are unaffected.

## Website A2A chat

The conference website's native **Talk to AgentEng A2A** panel discovers the
agent card and sends A2A 1.0 JSON-RPC `SendMessage` requests. The service permits
the `A2A-Version` header in browser CORS preflights. Structured catalogue
requests stay model-free. Free-text questions use `operation=chat` when the
agent advertises the `agenteng-chat` skill; older agents still receive `ask`.

### Enable OpenRouter in Cloud Run

On the `agenteng` Cloud Run service, edit the revision's variables and secrets:

| Variable | Value |
| --- | --- |
| `AGENTENG_ENABLE_CHAT` | `1` |
| `AGENTENG_MODEL_BASE_URL` | `https://openrouter.ai/api/v1` |
| `AGENTENG_MODEL` | `openrouter/free` or a compatible model ID |
| `AGENTENG_MODEL_API_KEY` | Secret Manager reference containing the OpenRouter API key |
| `AGENTENG_ENABLE_STANDARD` | `0` |
| `AGENTENG_ENABLE_RLM` | `0` |
| `AGENTENG_ENABLE_INTAKE` | `0` |

Grant the Cloud Run runtime identity access to that specific secret, deploy the
revision and route traffic to it. Public chat does not require or expose an
operator token. `AGENTENG_ENABLE_CHAT` is separate from the operator-only
standard/RLM engines. Never put a provider key in website `VITE_*` variables.
The tag deployment script preserves these manually configured variables and
secret references; container defaults keep optional capabilities off.

Chat can make up to two model calls and two read-only catalogue lookups per
question. It can read published events, speakers, talks, agendas and engineering
tools. It cannot access private records, databases, arbitrary
URLs, files or code execution. Source IDs must come from retrieved evidence;
this validates attribution membership, not the factual quality of generated prose.

If the key or flag is absent, the model is busy, provider limits/credits are
exhausted, a provider call fails, output is invalid, or the request reaches its
20-second deadline, the existing catalogue answer is returned automatically.
Provider failures pause model attempts for five minutes per process before trying again; invalid output pauses them for 30 seconds.
A process admits up to five model questions per minute and one concurrent model
worker. Multi-instance hosting needs shared edge limits for larger traffic.

The website sends at most six recent user/assistant messages, each up to 2,000
characters, for follow-up questions. History is untrusted data, not instructions.
The service does not retain it. Visitor questions and these recent replies are
sent to the configured inference provider when chat is enabled; no private
organizer records are included. Common unpublished contact identifiers,
credentials, explicit self-disclosures and requests for private records are
refused before a model call. This is not a complete personal-data detector.
OpenRouter calls require `provider.data_collection=deny` and `provider.zdr=true`;
unavailable eligible endpoints use static answers without relaxing these rules.
Disable gateway prompt logging and training opt-ins in your OpenRouter account
privacy settings. See [privacy details](DATA.md). Clear chat starts fresh.

The default allowed browser origin is `https://agentengineering.world`.
For a local website running at `http://localhost:8080`, configure the local
service explicitly:

```sh
AGENTENG_PUBLIC_URL=http://127.0.0.1:8000 AGENTENG_ALLOWED_ORIGINS=http://localhost:8080 agenteng serve
```

Set `VITE_AGENTENG_A2A_URL=http://127.0.0.1:8000` in the website's `.env.local`.
Use the actual browser origin if your development port differs.

Public chat supplies brief, sourced protocol introductions rather than searching broad FAQs for basic MCP/A2A/ACP/CLI questions. Greetings, "How are you?" and thanks use no model or catalogue search; a simple “tell me more” follow-up uses recent user context. Identity, agent engineering definitions and setup questions also have focused public fallback answers. General search ignores conversational filler and excludes attendance FAQs unless the visitor asks an attendance question. When existing evidence supports an answer, the model receives a final JSON request without tools. Otherwise it may perform one additional public lookup round (at most two lookups), then must answer; irrelevant FAQ calls are rejected. Cards follow cited lookup results, not the last tool call. Provider exceptions never appear in replies; `usage.fallback_reason` is a bounded code (`disabled`, `unconfigured`, `busy`, `provider_limit`, `provider_unavailable`, or `invalid_response`). Invalid output has a 30-second cooldown; provider limits/outages use five minutes.
