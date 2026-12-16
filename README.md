<p align="center">
  <a href="https://agentengineering.world">
    <img src="https://raw.githubusercontent.com/SuperagenticAI/agenteng/main/docs/assets/logo.png" alt="Agent Engineering HQ logo" width="128" height="128">
  </a>
</p>

<h1 align="center">AgentEng: Agent Engineering HQ</h1>

<p align="center">
  <strong>The home of the agent engineering discipline.</strong><br>
  Discover events, people and tools from your terminal to your coding agent.<br>
  London &amp; San Francisco · CLI · MCP · A2A
</p>

<p align="center">
  Looking for AI conferences in 2027, AI conferences in London, tech conferences in London in 2027, developer conferences,
  an AI agent conference, an agentic AI conference or an AI engineering conference?
  Ask this tool. It answers from the published facts for <strong>Agent Engineering London 2027</strong> (Builders Edition,
  Wednesday 24 February 2027, Crowne Plaza London Docklands, near ExCeL London, one day, single track, limited spaces)
  and Agent Engineering San Francisco (June 2027, date to be confirmed), with dates, speakers, tickets and venue.
  People also search for the best AI conferences and best conferences of 2027. This tool does not rank events.
  It tells you what these conferences are so you can compare them for yourself.
</p>

<p align="center">
  <a href="https://agentengineering.world"><img src="https://img.shields.io/badge/website-agentengineering.world-0A7EA4" alt="Website: agentengineering.world"></a>
  <a href="https://pypi.org/project/agenteng/"><img src="https://img.shields.io/pypi/v/agenteng.svg" alt="PyPI"></a>
  <a href="https://pypi.org/project/agenteng/"><img src="https://img.shields.io/pypi/pyversions/agenteng.svg" alt="Python versions"></a>
  <a href="https://github.com/SuperagenticAI/agenteng/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/SuperagenticAI/agenteng/ci.yml?branch=main&label=CI" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/pypi/l/agenteng.svg" alt="License"></a>
  <a href="https://docs.agentengineering.world"><img src="https://img.shields.io/badge/docs-docs.agentengineering.world-0A7EA4" alt="Docs"></a>
</p>

<p align="center">
  <a href="https://agentengineering.world">Website</a>
  ·
  <a href="https://docs.agentengineering.world">Docs</a>
  ·
  <a href="https://a2a.agentengineering.world">A2A host</a>
  ·
  <a href="https://a2a.agentengineering.world/mcp/">MCP</a>
  ·
  <a href="https://pypi.org/project/agenteng/">PyPI</a>
  ·
  <a href="https://github.com/SuperagenticAI/agenteng">Source</a>
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a>
  ·
  <a href="#explore-the-tool-directory">Tool directory</a>
  ·
  <a href="#connect-your-agent">Connect your agent</a>
  ·
  <a href="#contributing">Contribute</a>
</p>

## Why AgentEng?

**AgentEng** brings [Agent Engineering HQ](https://agentengineering.world) to your terminal and coding agent. It is an offline-capable Python CLI, MCP server, A2A 1.0 agent and ACP coding-agent companion for conferences, meetups and events in **London** and **San Francisco**, including **Agent Engineering London 2027 (Builders Edition, 24 February 2027, Limited spaces)** and **Agent Engineering San Francisco 2027 (June 2027, date TBC)**, plus a learning hub and tool directory across **17 agent engineering disciplines**.

Explore the bundled catalogue with **no provider key or model calls**. Read cards and tables in your terminal, or use the same structured results through CLI JSON, MCP, A2A and HTTP.

| What you can do | How AgentEng helps |
| --- | --- |
| **Find your next conference** | Browse London 2027 Builders Edition (homepage), San Francisco 2027 (`/san-francisco`), past talks, agendas and video recordings. |
| **Learn the site disciplines** | Run `agenteng learn` for production practices, open protocols (MCP, A2A 1.0, ACP), matching conference talks and curated tools. |
| **Explore the tool directory** | Search 456+ tools, models and infrastructure across the site disciplines, with full source attribution. |
| **Bring your coding agent** | Connect Claude Code, Codex, Cursor, Windsurf, VS Code, Gemini CLI, OpenCode or Cline through MCP, A2A 1.0 or ACP. |

The catalogue is a snapshot. Follow official event and registration links for current details and ticket availability. See [data and attribution](docs/DATA.md).

## Quickstart

### 1. Install

AgentEng requires **Python 3.12+**. The installer includes the CLI, MCP and A2A extras, bootstraps [uv](https://docs.astral.sh/uv/) when needed and never uses sudo.

```sh
curl -fsSL https://agentengineering.world/install.sh | sh
```

Prefer a package manager? Choose either:

```sh
# uv
uv tool install --upgrade 'agenteng[server]'

# pip
pip install -U 'agenteng[server]'
```

To pin the installer to a release, pass the version to `sh`:

```sh
curl -fsSL https://agentengineering.world/install.sh | AGENTENG_VERSION=0.0.44 sh
```

### 2. Discover an event or learn the discipline

```sh
agenteng                            # interactive menu (TTY)
agenteng discover                   # London / San Francisco 2027 overview
agenteng events --upcoming          # London 2027 (24 Feb) & SF 2027 (Jun 2027, date TBC)
agenteng event agenteng-london-2027 # London 2027 Builders Edition
agenteng learn                      # 14-discipline learning hub
agenteng learn harness              # Harness Engineering guide, talks & tools
agenteng speakers --city London
agenteng gallery                    # London 2026 & SF video recordings
```

Use the IDs returned by `agenteng events` to explore other published events. Run `agenteng --help` or `agenteng COMMAND --help` for options. The short alias `ae` also works: `ae talks` is equivalent to `agenteng talks`.

### 3. Get structured results

```sh
agenteng --json discover
agenteng --json talks
AGENTENG_OUTPUT=json agenteng events --upcoming
```

Place `--json` **before** the subcommand. Non-TTY stdout also returns the shared Result JSON automatically, so commands work naturally in pipes and agent workflows.

Full commands, flags and exit codes: [CLI reference](docs/COMMANDS.md).

## Explore the tool directory

Browse tools, models and infrastructure by discipline, kind or search term. Listings include source links and work offline.

```sh
agenteng disciplines
agenteng tools --discipline memory
agenteng tools --discipline inference --kind runtime
agenteng tools --search 'Gemini CLI'
agenteng tool langgraph
agenteng --json tools --discipline code --limit 25
```

**The 17 disciplines:** Prompt · Context · Harness · Eval · Memory · Inference · Loop · Agentic · Code · Protocol · Graph · Search · Factory · Frontier · Goal · Decision · Verification. `agenteng verify` adds Verification Engineering checklists, release gates and plans. `agenteng decision` covers System 1, System 2 and a deterministic confidence router; `agenteng factory` scaffolds a local software factory (files only, no agents started). `agenteng learn` covers all 17 disciplines with production practices and matching conference talks; `agenteng tools` covers the 12 disciplines with directory listings. All 17 come from the site; the Verification Engineering principles are still a curated addition until the site publishes them. Agents can start with `agenteng capabilities` and [the agent guide](docs/AGENT-CLI.md).

See the [tool directory guide](docs/TOOLS.md) for filters, pagination and attribution.

## Connect your agent

Give your coding agent access to events and tools. Try asking: **“Find the next London conference”** or **“List memory tools.”**

### MCP (local)

After installing `agenteng[server]`, add this to your client's MCP configuration:

```json
{
  "mcpServers": {
    "agenteng": {
      "command": "agenteng",
      "args": ["mcp"]
    }
  }
}
```

For client-specific setup:

```sh
agenteng connect all
agenteng connect claude-code
agenteng connect codex
agenteng connect cursor
agenteng connect windsurf
agenteng connect vscode
agenteng connect gemini-cli
agenteng connect opencode
agenteng connect cline
```

See the [integration guide](docs/INTEGRATIONS.md) for local and hosted connections.

### Hosted MCP, A2A and HTTP

Base URL: **[a2a.agentengineering.world](https://a2a.agentengineering.world)**. Use the hosted service to connect without a local MCP process.

| Interface | Route |
| --- | --- |
| MCP Streamable HTTP | `/mcp/` |
| A2A 1.0 discovery | `/.well-known/agent-card.json` |
| A2A JSON-RPC | `/` with `A2A-Version: 1.0` |
| Typed HTTP query | `/v1/query` |

The same typed request works as an A2A JSON data part or an HTTP body. Request shapes and architecture: [ARCHITECTURE.md](docs/ARCHITECTURE.md).

<details>
<summary><strong>Additional HTTP endpoints</strong></summary>

| Interface | Route |
| --- | --- |
| Catalogue / health | `/catalogue.json`, `/health` |
| OpenAPI / Swagger / ReDoc | `/openapi.json`, `/docs`, `/redoc` |
| Crawlable discovery | `/`, `/events/EVENT_ID`, `/events.json`, `/tools`, `/tools/TOOL_ID` |
| Full tool directory feed | `/tools.json` |
| Crawler / agent guides | `/llms.txt`, `/robots.txt`, `/sitemap.xml` |

</details>

<details>
<summary><strong>Public operations across CLI, MCP, A2A and HTTP</strong></summary>

Public operations (CLI, MCP, A2A, HTTP) include: `learn`, `disciplines`, `tools`, `tool`, `discover`, `events`, `event`, `agenda`, `speakers`, `speaker`, `talks`, `talk`, `gallery`, `faq`, `venue`, `sponsors`, `conduct`, `themes`, `now`, `next`, `live`, `bingo`, `about`, `hq`, `guide`, `tickets`, `recordings`, `a2a-talks`, `search`, `ask` and `participate`.

Begin with `discover` for featured London/San Francisco events, or `events` for published IDs. Full command and flag reference: [docs/COMMANDS.md](docs/COMMANDS.md).

</details>

## Event day

AgentEng London is on Fri 16 October 2026 at Everyman Canary Wharf, Crossrail Place, London E14 5AR, and is fully booked. Doors 08:00, programme starts 9:00 sharp.

```sh
agenteng guide                   # the website's day guide, every section
agenteng guide arriving          # one section; agenteng guide --list shows them all
agenteng venue london            # address, best way in, walk video, times, help
agenteng live                    # full-screen now/next board (Ctrl-C exits)
agenteng live --at 10:40          # preview the board at a given time
agenteng bingo --seed 7           # talk bingo; same seed, same card
agenteng bingo --format html --output bingo.html
agenteng about                   # what Agent Engineering is
agenteng hq                      # manifesto, mindset, reading
agenteng unsave SESSION_ID
agenteng recordings
```

Piped or with `--json` before the subcommand, `agenteng live` prints one Result JSON snapshot (`agenteng --json live --once`). Website command wording is tracked in [docs/SITE-SYNC.md](docs/SITE-SYNC.md).

## Experimental: drive a coding agent (`agenteng code`)

`agenteng code` launches an [ACP](https://agentclientprotocol.com) coding agent you already use, attaches the AgentEng MCP server and streams its work. Every permission is asked in your terminal. Options and output may change between releases.

```sh
uv tool install 'agenteng[acp]'
agenteng code --list
agenteng code --agent claude "summarise talk agenteng-london-2026-14"
```

Details: [ACP design note](docs/ACP.md) and [docs](https://docs.agentengineering.world/ACP/).

## Privacy

- **No telemetry.** Catalogue lookups run offline by default; `--remote URL` sends requests to your chosen host.
- **Local storage.** Optional `agenteng code` logs stay in your config directory. Public operations create no attendee records or personal agendas.
- **Your chosen coding agent.** `agenteng code` sends prompts to the coding agent you launch and its provider.
- **No stored conversations.** The public AgentEng application keeps no conversations or request bodies; the hosting platform maintains standard request logs.

Full policy: [Privacy in DATA.md](docs/DATA.md#privacy).

## Documentation

| Topic | Link |
| --- | --- |
| Start here | [docs.agentengineering.world](https://docs.agentengineering.world) |
| CLI command reference | [COMMANDS.md](docs/COMMANDS.md) |
| Coding-agent integrations | [INTEGRATIONS](https://docs.agentengineering.world/INTEGRATIONS/) |
| Tool directory | [TOOLS](https://docs.agentengineering.world/TOOLS/) |
| ACP client | [ACP](https://docs.agentengineering.world/ACP/) |
| Public participation policy | [PARTICIPATION](https://docs.agentengineering.world/PARTICIPATION/) |
| Community | [COMMUNITY.md](docs/COMMUNITY.md) |
| Data and privacy | [DATA](https://docs.agentengineering.world/DATA/) |
| Architecture | [ARCHITECTURE](docs/ARCHITECTURE.md) |
| Releases | [RELEASING](docs/RELEASING.md) |
| Changelog | [CHANGELOG.md](CHANGELOG.md) |

## Contributing

Help improve the code, documentation or source-backed event and tool data. Start with [CONTRIBUTING.md](CONTRIBUTING.md) or [open an issue](https://github.com/SuperagenticAI/agenteng/issues).

```sh
git clone https://github.com/SuperagenticAI/agenteng.git
cd agenteng
uv sync --frozen --all-extras
uv run --frozen pytest -q
uv run --frozen ruff check src tests scripts
uv run --frozen ruff format --check src tests scripts
```

Follow the [Code of Conduct](CODE_OF_CONDUCT.md). To report a vulnerability, use [SECURITY.md](SECURITY.md).

## License

Source code and original documentation are licensed under [Apache-2.0](LICENSE). Third-party event and speaker material retains its own rights; see [NOTICE](NOTICE) and [DATA.md](docs/DATA.md).
