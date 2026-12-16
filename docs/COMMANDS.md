# Command reference

Every visible `agenteng` command and subcommand, with its main options and one
real example. It is built from the CLI's own help text for 0.0.31, and a test checks
that every visible command and option is listed here. Agents should read
[Using agenteng from an AI agent](AGENT-CLI.md) and `agenteng capabilities`.
Run `agenteng COMMAND --help` for the same text in your terminal.

`ae` is a short alias for developers in their own terminal: `ae talks` is the same
as `agenteng talks`. Docs and the website always write `agenteng`.

## Global options

```text
agenteng [GLOBAL OPTIONS] COMMAND [ARGS]...
```

| Option | Meaning |
| --- | --- |
| `--json` | Print the shared Result JSON. It works before or after the command: `agenteng --json talks` or `agenteng talks --json`. |
| `--fields`, `--fields LIST` | Only these top-level Result fields in JSON, comma-separated, for example `--fields answer,data`. Implies JSON. Works before or after the command. |
| `--no-input` | Never open menus or pickers (same as `AGENTENG_NO_INPUT=1`). |
| `--remote URL` | Send the request to a hosted AgentEng server, for example `https://a2a.agentengineering.world`, instead of the bundled offline catalogue. |
| `--catalogue FILE` | Use a local public catalogue JSON file. |
| `--version` | Print `agenteng, version 0.0.31` as plain text. |
| `-h`, `--help` | Show help for `agenteng` or any command. |

With no command in a terminal, `agenteng` opens the interactive menu. Without a
terminal it prints the help text.

City shortcuts: commands that take a city also accept the website wording
`--london` and `--sf` (or `--san-francisco`). City values accept slugs such as
`san-francisco` and `sf`. Commands that take an `EVENT_ID` also accept a city
(`london`, `san-francisco`) and use that city's next event, else its latest one.

## Output and JSON

On a terminal, commands print cards and tables. Agents and scripts get the
**Result JSON** in any of three ways:

- `agenteng --json talks` or `agenteng talks --json`;
- an AI agent shell: `AI_AGENT`, `CLAUDECODE`, `CURSOR_AGENT`, `GEMINI_CLI`, `CODEX_SANDBOX`, `OPENCODE`, `COPILOT_CLI` or `ANTIGRAVITY_AGENT` is set (`AGENTENG_AGENT=1` marks one yourself, `AGENTENG_AGENT=0` ignores them, `AGENTENG_OUTPUT=text` keeps cards on a terminal);
- `AGENTENG_OUTPUT=json agenteng talks`;
- piping stdout, for example `agenteng talks | jq .`.

The Result JSON is the same object MCP, A2A and `POST /v1/query` return:

| Field | Meaning |
| --- | --- |
| `status` | `ok`, `not_found`, `unavailable` or `error`. |
| `answer` | One short human sentence. |
| `data` | The records: a list, or an object for single-record commands. |
| `sources` | Published sources behind the answer: `id`, `url`, `text`, `event_id`, `kind`. |
| `catalogue_version` | Version of the bundled or hosted catalogue. |
| `evaluated_at`, `published_at` | When the answer was made and when the catalogue was published (ISO 8601). |
| `stale` | `true` when the catalogue is older than the configured maximum age. |
| `engine` | `lookup` unless a model engine was explicitly requested and enabled. |
| `usage` | Model usage, empty for lookups. |
| `artifact` | A file body for `--format ics`, bingo `text`/`svg`/`html`, else `null`. |

When a command returns an `artifact` and you do not pass `--output` or `--json`,
the artifact itself is printed (for example the `.ics` text).

These print something other than Result JSON:

| Command | Output |
| --- | --- |
| `agenteng --version` | Plain text: `agenteng, version 0.0.31`. |
| `agenteng connect CLIENT` | Plain-text setup instructions, never JSON. |
| `agenteng code --list` | A table on a terminal; with `--json` or piped, `{"registry": URL, "agents": [...]}`. |
| `agenteng code --json PROMPT` | Newline-delimited JSON events, one per line. |
| `agenteng live` | A full-screen board on a terminal; with `--json` or piped, one Result JSON snapshot. |
| `agenteng inbox list`, `agenteng inbox review` | Plain JSON records for the organizer, not a Result. |
| `agenteng mcp`, `agenteng serve` | Long-running servers. |
| `agenteng capabilities` | Always JSON: every command, option, choice, exit code and the output contract. `--schema` adds the Result and Request JSON Schemas. |

## Exit codes

| Code | When |
| --- | --- |
| `0` | Success, including an **empty but valid** result. |
| `1` | Unavailable feature, invalid input or a failed request. |
| `2` | Usage error: unknown option, missing argument or invalid choice. |
| `3` | Not found: unknown ID or no single match (Result `status` `not_found`). |
| `130` | `agenteng code` turn cancelled with Ctrl-C. |

**Empty but valid** means a list or snapshot command ran correctly and found
nothing: `agenteng now` between sessions,
`agenteng search` with zero hits, or `agenteng talks --search` with no match.
These exit `0`. Their Result JSON is unchanged, so `status` is still `not_found`
with an empty list (or a snapshot whose `session` is `null`). Check `data`, not
the exit code, to tell empty from full. The commands this applies to are
`events`, `speakers`, `talks`, `faq`, `themes`, `sponsors`, `recordings`,
`a2a-talks`, `search`, `ask`, `agenda`, `now`, `next` and `live`.

An unknown ID exits `3` with `status` `not_found`: `agenteng event nope`,
`agenteng speaker nope`, `agenteng tool nope`, `agenteng talk nope` or
`agenteng now nope`. In 0.0.43 and earlier these exited `1`; scripts that test for `1`
should accept `3` (or check for any non-zero code).

## Events and programme

### agenteng events

List events with published date precision and current state.

CITY is optional: London or San Francisco (slugs such as san-francisco work).

```text
agenteng events [OPTIONS] [CITY]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--city` TEXT | London or San Francisco (slugs such as san-francisco work). |  |
| `--upcoming`, `--next` | Only upcoming events. |  |
| `--past`, `--history`, `--previous` | Only past events. |  |
| `--latest` | Only the most recently held event in the selected city. |  |

`agenteng events --next` (and `--upcoming`) lists upcoming events with London 2027 first, then San Francisco 2027. `agenteng events --london --latest` is the current latest London community event (Agents in Production at MongoDB, `london-mongodb-2026`). The published alias `mongodb-london` also works with `event`, `faq` and other event-id options (`agenteng faq --event mongodb-london`). `agenteng event --london` still opens the AgentEng London 2026 conference. The alias `london-2027` and the hidden flag `--london-2027` open the Builders Edition (24 February 2027, Crowne Plaza London Docklands).

```sh
agenteng events --city London --upcoming
agenteng events --london --latest
```

### agenteng event

Read one event by its published ID (or a city: london, san-francisco).

EVENT_ID is an event ID from agenteng events, or a city. Omit it in a terminal to pick one.

```text
agenteng event [OPTIONS] [EVENT_ID]
```

```sh
agenteng event agenteng-london-2026
```

### agenteng agenda

Read an event's public agenda; optionally export .ics.

EVENT_ID is an event ID or a city (london, san-francisco). Omit it in a terminal to pick one.

```text
agenteng agenda [OPTIONS] [EVENT_ID]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--topic` TEXT | Only sessions matching this text, for example memory. |  |
| `--format` CHOICE | json for Result JSON, ics for a calendar file. One of: `json`, `ics`. | `json` |
| `--output` FILE | Write an .ics calendar when --format ics. |  |

```sh
agenteng agenda agenteng-london-2026 --format ics --output london.ics
```

### agenteng speakers

List published speakers with roles, companies, talks and abstracts.

```text
agenteng speakers [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--event` TEXT | Only speakers at this event ID. |  |
| `--city` TEXT | Only speakers in London or San Francisco. |  |
| `--search` TEXT | Match name, company, talk title or abstract. |  |

```sh
agenteng speakers --city London --search memory
```

### agenteng speaker

Read one speaker: bio fields, links, projects, disciplines and full abstract.

SPEAKER_ID is a speaker ID from agenteng speakers, for example samuel-colvin.

```text
agenteng speaker [OPTIONS] SPEAKER_ID
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--event` TEXT | Event ID, when the speaker appears at more than one. |  |

```sh
agenteng speaker samuel-colvin
```

### agenteng gallery

List the video gallery, or read one item by SLUG.

Mirrors agentengineering.world/gallery: the London 2026 recordings (the welcome video, published talks, lightning talks, and any talk still marked recording coming soon) and the San Francisco event recaps. A2A talks are AI-generated and only appear with --a2a or --city Online, after the event videos.

```text
agenteng gallery [OPTIONS] [SLUG]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--city` TEXT | Only items in this city, for example London or San Francisco. |  |
| `--event` TEXT | Only items from this event ID. |  |
| `--topic` TEXT | Only items on this topic or discipline, for example Code. |  |
| `--search` TEXT | Match title, abstract or speaker. |  |
| `--speaker` TEXT | Only items by this speaker ID. |  |
| `--a2a` | Also list the AI-generated A2A talks, after the event videos. |  |
| `--limit` INTEGER RANGE | Maximum items to list. | `20` |

```sh
agenteng gallery --city London
agenteng gallery london-2026-welcome
```

The primary command for videos. Order follows [/gallery](https://agentengineering.world/gallery): the [London 2026 recordings](https://agentengineering.world/london-2026/videos) (the welcome video `iTV8VSrVJEk`, then the eight programme talks in the site's recording order, seven of them with published YouTube IDs, then the lightning talks `PAI0XECBeSM`). Alexander Korchagin's talk is still marked "Recording coming soon, awaiting approval." Meryem Arik's programme talk is not on the recordings page, so it does not appear here; use `agenteng talks` for the full speaker programme. The San Francisco tab has two event recaps (kind `event-recap`, a short recap of the evening, not a talk recording): Code Engineering San Francisco (`eyuQSOIuG_0`, event page `/san-francisco/events/code-engineering-2026`) and Harness Engineering San Francisco (the old slug `sf-harness-engineering-2026-full-event` still resolves). Each row carries `slug`, `gallery_kind` (`talk`, `event-recording`, `event-recap` or `a2a`), `summary` and `recording_notice` when the site publishes them, `gallery` (`london`, `san-francisco` or `a2a`), `status` (`recorded`, `recording-coming-soon` or `upcoming`), `status_label`, `youtube_id` and `video_url` when published, and `talk_url` (`/gallery/<slug>`). Transcripts are included only when the website publishes one; none are published today. A2A talks keep their AI-generated label and the A2A disclaimer; `agenteng a2a-talks` remains the dedicated view. Over MCP, A2A and REST use `{"operation":"gallery"}` with optional `city`, `event_id`, `topic`, `query`, `speaker_id` and `include_a2a`, or `{"operation":"talk","session_id":"<slug>"}` for one item.

### agenteng talks

List programme talks with full abstracts, or read one talk by SLUG.

Every speaker talk: AgentEng London 2026, Code Engineering San Francisco and the Harness Engineering San Francisco sessions, each with its recording status. For videos use agenteng gallery. SLUG is a gallery slug, session ID or speaker ID.

```text
agenteng talks [OPTIONS] [SLUG]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--city` TEXT | Only items in this city, for example London or San Francisco. |  |
| `--event` TEXT | Only items from this event ID. |  |
| `--topic` TEXT | Only items on this topic or discipline, for example Code. |  |
| `--search` TEXT | Match title, abstract or speaker. |  |
| `--speaker` TEXT | Only items by this speaker ID. |  |
| `--limit` INTEGER RANGE | Maximum items to list. | `20` |

```sh
agenteng talks --city "San Francisco" --topic Code
agenteng talks london-2026-say-less-grade-harder
```

Which to use: `gallery` is the video gallery (what is recorded and what is coming), `talks` is the speaker programme (who talked about what, with abstracts). London talks appear in both, with the same slug and status. Code Engineering San Francisco talks have no gallery page, so they appear only in `talks` and link to `/san-francisco/events`. `talks` never lists event recordings or A2A talks. Over MCP, A2A and REST use `{"operation":"talks"}` with the same filters.

### agenteng talk

Read one talk by talk slug, session ID, speaker ID, or --search text.

IDENTIFIER is a gallery slug, session ID or speaker ID from agenteng talks
or agenteng gallery.

```text
agenteng talk [OPTIONS] [IDENTIFIER]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--event` TEXT | Only look in this event ID. |  |
| `--search` TEXT | Find the talk by title or abstract text. |  |

```sh
agenteng talk samuel-colvin
```

### agenteng faq

Read published FAQ answers from the conference website.

```text
agenteng faq [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--event` TEXT | Only FAQ entries for this event ID. |  |
| `--search` TEXT | Match FAQ question or answer text. |  |

```sh
agenteng faq --search tickets
```

### agenteng venue

Read venue address, directions, arrival times, help contacts and accessibility notes. London 2027 is at Crowne Plaza London Docklands (`agenteng venue london-2027`); London 2026 stays at Everyman Canary Wharf (`agenteng venue agenteng-london-2026`).

For London this includes how to get there from Canary Wharf Elizabeth line station, the walk video and where registration was. Before and on the day it also shows doors, arrival and start times and the published help contacts; once the event is over (16 October 2026) those are hidden and the day guide is labelled as an archive.

EVENT_ID is an event ID or a city (london, san-francisco). Omit it in a terminal to pick one. `--london-2027`, `--london-2026` and `--sf-2027` pick that edition, as the website writes them.

```text
agenteng venue [OPTIONS] [EVENT_ID]
```

```sh
agenteng venue london
agenteng venue --london-2027
```

### agenteng sponsors

List published sponsors and London support options.

```text
agenteng sponsors [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--city` TEXT | Only sponsors in London or San Francisco. |  |

```sh
agenteng sponsors --city London
```

### agenteng conduct

Read the published code of conduct summary and report contact.

```text
agenteng conduct [OPTIONS]
```

```sh
agenteng conduct
```

### agenteng themes

List the London programme tracks from the website.

```text
agenteng themes [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--disciplines` | List the engineering disciplines instead (same as agenteng disciplines). |  |

```sh
agenteng themes
agenteng themes --disciplines
```

`themes` lists the four London programme tracks (Agent Optimization, Agent Experience, Agentic Coding and Agentic Business Models). The website prints its disciplines under `agenteng --themes` and `agenteng --list-disciplines`, so both forms run `agenteng disciplines`.

### agenteng tickets

Read the published registration status, ticket tiers and registration link.

London 2026 was fully booked and since 16 October 2026 prints "The event was fully booked." London 2027 shows the published tiers (Early bird, Regular, Late bird) and the Luma registration link; live availability is confirmed only on that page. Event cards label the link of a past event "Event page:" instead of "Register:".

EVENT_ID is an event ID or a city (london, san-francisco). Omit it in a terminal to pick one. `--london-2027`, `--london-2026` and `--sf-2027` pick that edition.

```text
agenteng tickets [OPTIONS] [EVENT_ID]
```

```sh
agenteng tickets london
agenteng tickets --london-2027
```

### agenteng recordings

Find published recordings.

```text
agenteng recordings [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--event` TEXT | Only recordings from this event ID. |  |
| `--city` TEXT | Only recordings from London or San Francisco. |  |

```sh
agenteng recordings --city London
```

Lists the [London 2026 recordings page](https://agentengineering.world/london-2026/videos), event recordings and gallery recordings with a published YouTube video, without duplicates. That includes the published London 2026 talks, the welcome and lightning-talk videos, the Agents in Production at MongoDB recording (`https://www.youtube.com/watch?v=Cn3t7ucLVcE`), and the Code Engineering and Harness Engineering San Francisco event recaps (marked `"kind": "event-recap"`). When some London 2026 talk recordings are still coming soon the answer says so and points to `agenteng gallery --city London`. A2A videos are listed by `agenteng a2a-talks`, not here.

### agenteng a2a-talks

List the Agent-to-Agent (A2A) Talks: AI-generated videos, not conference talks.

```text
agenteng a2a-talks [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--topic` TEXT | Only videos with this discipline tag, for example memory. |  |

```sh
agenteng a2a-talks --topic memory
```

These videos are produced by the Agent Engineering team using AI. They are separate from the conference programme and are not created, reviewed or endorsed by our speakers. Every answer carries this disclaimer, and the videos never appear in `speakers` or `agenda`; `gallery` lists them only with `--a2a` or `--city Online`, after the event videos, and `talks` never does. Over MCP, A2A and REST use `{"operation":"a2a-talks"}` with an optional `topic`. The website badge `agenteng --agent-to-agent` runs the same command.

## At the event

### agenteng guide

The published day guide: arriving, getting here, registration, Q&A and help.

SECTION is optional, for example arriving, getting-here, registration, qna, help or facts. Omit it for the whole guide; use --list to see every section. After the event the guide is shown as "Day guide (archive)" with the site's past-tense lead, and the interactive menu drops the live now/next board.

```text
agenteng guide [OPTIONS] [SECTION]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--list` | List the day guide sections. |  |
| `--section` SECTION | Show one section, same as the SECTION argument. |  |
| `--event` TEXT | Event ID; the guide is published for London only. |  |

Sections follow the website's /guide page: `facts` (quick facts), `arriving`, `getting-here`, `registration`, `social-area`, `speaker-area`, `lunch`, `qna`, `photography`, `phones`, `seating`, `help` and `after`. Section titles also work, for example `agenteng guide "Lunch and drinks"`. The website wording `agenteng guide --london` runs the whole guide.

```sh
agenteng guide
agenteng guide arriving
agenteng guide --list
agenteng --json guide help
```

### agenteng now

Show what is on now from the published timed agenda.

EVENT_ID is an event ID or a city; defaults to the live conference.

```text
agenteng now [OPTIONS] [EVENT_ID]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--at` TEXT | Pretend it is this time: ISO (2026-10-16T10:15) or HH:MM on the event day. |  |
| `--screen` | Full-screen venue display; same as `agenteng live`. |  |

```sh
agenteng now agenteng-london-2026 --at 10:40
```

### agenteng next

Show the next published session from the timed agenda.

EVENT_ID is an event ID or a city; defaults to the live conference.

```text
agenteng next [OPTIONS] [EVENT_ID]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--at` TEXT | Pretend it is this time: ISO (2026-10-16T10:15) or HH:MM on the event day. |  |

```sh
agenteng next agenteng-london-2026 --at 10:40
```

### agenteng live

Full-screen now/next board for venue screens. Ctrl-C exits.

Piped or with --json it prints one Result JSON snapshot instead.

```text
agenteng live [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--event` TEXT | Event ID or city; defaults to the live conference. |  |
| `--refresh` INTEGER | Seconds between screen refreshes. | `30` |
| `--at` TEXT | Pretend it is this time: ISO (2026-10-16T10:15) or HH:MM on the event day. The clock then runs forward from it. |  |
| `--once` | Draw one frame and exit (no full screen). |  |

```sh
agenteng live --event london --at 10:40 --refresh 15
```

### agenteng bingo

Talk bingo from published talk terms. Local only; nothing is sent.

```text
agenteng bingo [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--event` TEXT | Event ID or city; defaults to the London conference. |  |
| `--size` CHOICE | Grid size: 5x5 with a free centre, or 4x4. One of: `4`, `5`. | `5` |
| `--seed` INTEGER | Same seed, same card. Printed on every card. |  |
| `--format` CHOICE | Printable text, SVG or HTML. Default: a card in the terminal, JSON when piped. One of: `text`, `svg`, `html`, `json`. |  |
| `--output` FILE | Write the card to a file. |  |
| `--play` | Mark squares as you hear them (terminal only). |  |

```sh
agenteng bingo --seed 7 --size 4 --format html --output bingo.html
```

## Search and ask

### agenteng search

Search public sources without model calls.

QUERY is the text to find in published talks, speakers, FAQ, themes and site pages.

```text
agenteng search [OPTIONS] QUERY
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--event` TEXT | Only search this event ID. |  |
| `--city` TEXT | Only search London or San Francisco. |  |

```sh
agenteng search 'context engineering' --city London
```

### agenteng ask

Find attributed excerpts, or explicitly request an enabled model engine.

QUERY is a plain question, for example "When is the next London conference?".

```text
agenteng ask [OPTIONS] QUERY
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--event` TEXT | Only answer from this event ID. |  |
| `--engine` CHOICE | lookup needs no model; standard and rlm need a server-side enabled model. One of: `lookup`, `auto`, `standard`, `rlm`. | `lookup` |

```sh
agenteng ask 'When is the next London conference?'
```

### agenteng query

Execute the same JSON request accepted by MCP and A2A.

PAYLOAD is one Request JSON object, for example '{"operation":"events"}'.

```text
agenteng query [OPTIONS] PAYLOAD
```

```sh
agenteng query '{"operation":"events","city":"London","upcoming":true}'
```

## Agent capabilities

### agenteng capabilities

Machine-readable description of every command, option, exit code and output contract.

Always prints JSON. Agents can read this once instead of parsing `--help` text.

```text
agenteng capabilities [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--schema` | Include the Result and Request JSON Schemas. |  |

```sh
agenteng capabilities --schema
```

## Agent Engineering HQ and discovery

### agenteng about

What Agent Engineering is, who runs it, and how to connect your agent.

```text
agenteng about [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--chair` | Only the conference chair. |  |
| `--organiser`, `--organizer` | Only the organiser. |  |
| `--connect` | Only how to connect agents. |  |
| `--london-2027`, `--london-2026`, `--sf-2027` | Read that edition's overview, the same answer as `agenteng event agenteng-london-2027`. |  |

```sh
agenteng about --connect
```

### agenteng hq

Agent Engineering HQ: the manifesto, the mindset and further reading.

SECTION is optional: manifesto, mindset or reading. Omit it for all three.

```text
agenteng hq [OPTIONS] [[manifesto|mindset|reading]]
```

```sh
agenteng hq manifesto
```

### agenteng discover

Find AgentEng London/San Francisco events and agent connection details.

```text
agenteng discover [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--city` TEXT | London or San Francisco. |  |

```sh
agenteng discover --city 'San Francisco'
```

### agenteng participate

Find organizer contact and guidance for talk/event ideas.

EVENT_ID is optional. `agenteng participate --london-2027` (or `agenteng participate agenteng-london-2027`) adds that edition's speaking policy as the site publishes it: speaking is by invitation.

```text
agenteng participate [OPTIONS] [EVENT_ID]
```

```sh
agenteng participate
agenteng participate --london-2027
```

## Tool directory and learning hub

### agenteng learn

Explore offline learning resources, talks, tools and practices across the site disciplines.

DISCIPLINE is optional, for example harness, context, memory, eval, protocol, code, factory, frontier, verification or decision.

```text
agenteng learn [OPTIONS] [[prompt|context|harness|eval|memory|inference|loop|agentic|code|protocol|graph|search|factory|decision|verification]]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--search` TEXT | Search learning resources by discipline or keyword. |  |

```sh
agenteng learn
agenteng learn harness
agenteng learn protocol
```

### agenteng disciplines

List the site's disciplines, tool counts and available filters.

```text
agenteng disciplines [OPTIONS]
```

```sh
agenteng disciplines
```

Lists all site disciplines from `disciplines.ts`, in site order, plus the Verification Engineering principles, which the site does not publish yet, with listed and total tool counts from the tool directory. Factory Engineering (`factory`), Frontier Engineering (`frontier`), Goal Engineering (`goal`), Verification Engineering (`verification`) and Decision Engineering (`decision`) have no tool listings yet: their `tool_count` is `null` and they carry `"note": "no tool listings yet"`. `tools --discipline frontier` (and factory, goal, verification or decision) returns that clean answer with status `ok`, not an error; for verification it also points at `agenteng tools --discipline eval`. When a discipline has `principles` or an `origin` credit (`label` and source link), both appear in the table, in JSON, and in the MCP and A2A answer text. Those fields are optional and are omitted when neither the site nor a curated override supplies them. Ask routing resolves `frontier` and `frontier engineering` to this discipline, so questions such as "what is frontier engineering" return its definition, principles and origin. `tools --discipline` accepts the twelve disciplines that have listings, plus factory, decision, frontier, goal and verification for the empty listing answer. Also runs as `agenteng themes --disciplines`, `agenteng --themes` and `agenteng --list-disciplines`.

### agenteng tools

Browse the full tool directory offline; alphabetical, paginated and model-free.

```text
agenteng tools [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--discipline` CHOICE | Only tools in this discipline. One of: `prompt`, `context`, `harness`, `eval`, `memory`, `inference`, `loop`, `agentic`, `code`, `protocol`, `graph`, `search`, `factory`, `decision`, `verification`. |  |
| `--kind` CHOICE | Only tools of this kind. One of: `agent`, `framework`, `cli`, `ide`, `extension`, `sandbox`, `connector`, `protocol`, `registry`, `model`, `runtime`, `hosting`, `database`, `search`, `evaluation`, `observability`, `security`, `browser`, `app`, `embedding`, `documentation`. |  |
| `--category` TEXT | Exact source category; use agenteng --json disciplines to find categories. |  |
| `--search` TEXT | Match names, aliases, IDs and category tags. |  |
| `--limit` INTEGER | Tools per page. | `20` |
| `--offset` INTEGER | Skip this many tools (next page). | `0` |
| `--status` CHOICE | Listing status to show; all shows every status. One of: `listed`, `hold`, `deprecated`, `all`. | `listed` |

```sh
agenteng tools --discipline memory --kind database --limit 10
```

### agenteng tool

Read a tool's links, tags, aliases and source provenance.

TOOL_ID is a tool ID from agenteng tools, for example langgraph.

```text
agenteng tool [OPTIONS] TOOL_ID
```

```sh
agenteng tool langgraph
```

## Verification Engineering

Vendor-neutral, offline guidance for showing that an agent system does what it claims. Design notes: [VERIFY.md](VERIFY.md). Every command except `verify a2a` is static and deterministic; floors and budgets are yours to set from evidence, and no benchmark figures are published.

### agenteng verify

Verification Engineering: readiness checklist, release gates, plans and agent card checks.

With no subcommand, prints what Verification Engineering is, its principles, the verify commands and the public references used.

```text
agenteng verify [OPTIONS] COMMAND [ARGS]...
```

```sh
agenteng verify
```

### agenteng verify checklist

Production-readiness checklist for an agent system, by area.

Twenty checks across scope, evaluation, deterministic checks, reliability, safety and permissions, answers, cost and latency, observability, judging, interoperability and release. Each row says what evidence to keep and whether an unmet check should block a release.

```text
agenteng verify checklist [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--area` TEXT | Only one area, for example safety, reliability or release. |  |

```sh
agenteng verify checklist
agenteng verify checklist --area safety
```

### agenteng verify gates

Release gates: which checks block a release and which only advise.

Deterministic gates (regression on a sealed held-out split, reliability across repeated runs, hard policy rules, injection and tool-abuse cases, output contract, tests preserved, cost and latency per successful task) can block. Model-judge scores are advisory. A named human signs off with a rollback target.

```text
agenteng verify gates [OPTIONS]
```

```sh
agenteng verify gates
```

### agenteng verify plan

A verification plan template for one agent goal.

GOAL is plain text (up to 300 characters). The plan always has eight sections; keywords add focused checks for coding, customer-facing, retrieval and multi-agent systems. The same goal always gives the same plan.

```text
agenteng verify plan [OPTIONS] GOAL...
```

```sh
agenteng verify plan "a coding agent that fixes failing tests"
```

### agenteng verify a2a

Read-only check of an A2A agent card from an HTTPS URL or a local JSON file.

A bare origin such as `https://agent.example` checks `/.well-known/agent-card.json`. One GET, no credentials or cookies, no redirects, 10 second timeout, 256 KiB cap. Plain HTTP is allowed only for localhost. Nothing is stored or logged. Checks: JSON object, required A2A 1.0 fields, `supportedInterfaces`, HTTPS interface URLs, complete and unique skills, input and output modes, provider, and declared security schemes. Prints the card's `sha256` digest and skill ids. Exits 1 when any check fails. Runs only in the local CLI: it refuses `--remote`, and `{"operation":"verify","section":"a2a"}` over REST, MCP or A2A returns `unavailable` because the hosted service makes no outbound requests.

TARGET is optional and defaults to the public AgentEng A2A agent (`AGENTENG_PUBLIC_URL`, `https://a2a.agentengineering.world` unless set), as the website writes `agenteng verify a2a`.

```text
agenteng verify a2a [OPTIONS] [TARGET]
```

```sh
agenteng verify a2a https://a2a.agentengineering.world
agenteng verify a2a ./agent-card.json
```

Over REST `/v1/query`, MCP and A2A: `{"operation":"verify"}`, `{"operation":"verify","section":"checklist","topic":"safety"}`, `{"operation":"verify","section":"gates"}` and `{"operation":"verify","section":"plan","query":"a support agent"}`.

## Decision Engineering

System 1, System 2 and the router between them. Static, deterministic content and one pure routing rule: no model calls, no network, nothing stored. The same answers come back over REST, MCP and A2A.

### agenteng decision

Decision Engineering: System 1, System 2 and the confidence router. No model calls.

With no subcommand, prints both modes, the routing rule and the public reference used.

```text
agenteng decision [OPTIONS] COMMAND [ARGS]...
```

```sh
agenteng decision
```

### agenteng decision system1

System 1: fast, intuitive. Cached policy, low latency, for routine low risk calls.

```text
agenteng decision system1 [OPTIONS]
```

```sh
agenteng decision system1
```

### agenteng decision system2

System 2: slow, deliberate. Plan, verify, commit, for high stakes calls.

```text
agenteng decision system2 [OPTIONS]
```

```sh
agenteng decision system2
```

### agenteng decision route

Route by confidence: at or above the threshold to System 1, below it to System 2. High stakes always go to System 2. Without `--confidence` it prints the rule; with it, it routes one call. The default threshold of 0.8 is an example; set yours from measured calibration.

```text
agenteng decision route [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--confidence` FLOAT | Route one call with this confidence (0 to 1). Omit to see the rule. |  |
| `--threshold` FLOAT | Confidence needed for System 1. Default 0.8. |  |
| `--stakes` CHOICE | High stakes always route to System 2. One of: `low`, `high`. |  |

```sh
agenteng decision route
agenteng decision route --confidence 0.65
agenteng decision route --confidence 0.95 --stakes high
```

Over REST `/v1/query`, MCP and A2A: `{"operation":"decision"}`, `{"operation":"decision","section":"system1"}`, `{"operation":"decision","section":"system2"}` and `{"operation":"decision","section":"route","confidence":0.65,"threshold":0.8,"stakes":"low"}`.

## Factory Engineering

A local software factory scaffold. `factory init DIR` writes files only into DIR, and never overwrites without `--force` or deletes anything. `up`, `status` and `logs` read and update files in that directory only. agenteng does not start agent processes, call a model or make a network request for any factory command: `factory.yaml` is a contract your own agents read, and they report progress by appending JSON lines such as `{"role": "planner", "event": "spec-12 -> 4 tasks"}` to `.agenteng-factory/log.jsonl` and by editing the `status:` first line of each spec. All four refuse `--remote`. Over REST, MCP and A2A, `{"operation":"factory"}` returns the roles and the `factory.yaml` template; the file sections (`init`, `up`, `status`, `logs`) return `unavailable` because the hosted service has no filesystem for callers.

### agenteng factory

Factory Engineering: scaffold a local software factory, then read its status and logs.

With no subcommand, prints the roles, the `factory.yaml` template and the files the commands use.

```text
agenteng factory [OPTIONS] COMMAND [ARGS]...
```

```sh
agenteng factory
```

### agenteng factory init

Write `factory.yaml` (roles planner, coder, reviewer), an example spec (`specs/spec-1.md`) and a local log (`.agenteng-factory/log.jsonl`) into DIRECTORY. Without DIRECTORY this is a dry run that lists what would be written and writes nothing. Existing files are never overwritten without `--force`; symlinks are never written through.

```text
agenteng factory init [OPTIONS] [DIRECTORY]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--force` | Overwrite factory.yaml and specs/spec-1.md if present. |  |

```sh
agenteng factory init ./my-factory
```

### agenteng factory up

Validate `factory.yaml` and record each role as ready in `.agenteng-factory/state.json`, with one log line per role. It starts nothing: "ready" means the role is declared and valid. DIRECTORY defaults to the current directory. Exits `3` with `status` `not_found` when there is no `factory.yaml`, like `factory status` and `factory logs`.

```text
agenteng factory up [OPTIONS] [DIRECTORY]
```

```sh
agenteng factory up ./my-factory
```

### agenteng factory status

Roles (ready or not up) and each spec's stage, read from `factory.yaml`, the state file and the first `status:` line of `specs/*.md`.

```text
agenteng factory status [OPTIONS] [DIRECTORY]
```

```sh
agenteng factory status ./my-factory
```

### agenteng factory logs

Recent entries from `.agenteng-factory/log.jsonl`, oldest first.

```text
agenteng factory logs [OPTIONS] [DIRECTORY]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--limit` INTEGER RANGE | How many recent entries to show. | `20` |

```sh
agenteng factory logs ./my-factory --limit 5
```

## Connect agents and run servers

### agenteng connect

Print A2A, MCP, ACP or CLI setup instructions without changing client configuration.

CLIENT is all, a2a, mcp, acp, cli, codex, claude-code, cursor, windsurf, vscode, gemini-cli, opencode, cline or generic. Output is plain text.

```text
agenteng connect [OPTIONS] {all|a2a|mcp|acp|cli|codex|claude-code|cursor|windsurf|vscode|gemini-cli|opencode|cline|generic}
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--transport` CHOICE | stdio runs agenteng mcp locally; http uses the hosted MCP server. One of: `stdio`, `http`. | `stdio` |
| `--url` TEXT | Hosted server base URL for A2A or HTTP MCP. | `https://a2a.agentengineering.world` |

```sh
agenteng connect all
agenteng connect a2a
agenteng connect mcp --transport http
agenteng connect acp
agenteng connect claude-code --transport http
agenteng connect gemini-cli
```

### agenteng mcp

Run one-tool MCP over stdio (install [mcp]).

```text
agenteng mcp [OPTIONS]
```

```sh
agenteng mcp
```

### agenteng acp

Run ACP 1.1 agent over stdio for Zed, JetBrains, VS Code and ACP editors (install [acp]).

```text
agenteng acp [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--coding` | Enable the local single-tool Python coding agent (requires `[coding]` and a local LLM API key). |  |
| `--mode` CHOICE | Permission policy for `--coding` mode (auto prompts only for dangerous actions). One of: `auto`, `strict`, `read-only`. | `auto` |

```sh
agenteng acp
```

### agenteng serve

Run the combined HTTP, MCP and A2A server (install [server]).

```text
agenteng serve [OPTIONS]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--host` TEXT | Address to listen on. | `127.0.0.1` |
| `--port` INTEGER | Port to listen on. | `8000` |
| `--access-log`, `--no-access-log` | Per-request access lines (client address, path, status). Off: the host's own request log is enough, and AgentEng adds none. |  |

```sh
agenteng serve --host 127.0.0.1 --port 8000
```

### agenteng code

Experimental: drive an ACP coding agent with AgentEng context (install [acp]).

Spawns the agent over the Agent Client Protocol, attaches the AgentEng MCP server and streams its reply. Every permission request is asked in the terminal; without a terminal it is rejected. Nothing is auto-approved.

With no PROMPT in a terminal (or with --chat) it opens a chat on one session: /help, /context ID, /agent, /exit or Ctrl-D. Ctrl-C cancels the current turn. With --chat and piped stdin, each line is one turn.

PROMPT is optional free text for one turn.

```text
agenteng code [OPTIONS] [PROMPT]...
```

| Option | Meaning | Default |
| --- | --- | --- |
| `--agent` TEXT | Agent to launch (see --list). Default: first installed. |  |
| `--agent-command` TEXT | Custom ACP agent command line, for example 'my-agent --acp'. |  |
| `--list` | Show known ACP agents and which are on PATH. |  |
| `--cwd` DIRECTORY | Working directory for the agent session (default: current directory). |  |
| `--context` TEXT | Attach a talk, event, speaker or tool:ID record to the prompt. Repeatable. |  |
| `--no-mcp` | Do not attach the AgentEng MCP server. |  |
| `--npx` | Launch a missing npm-distributed agent through npx. |  |
| `--show-thoughts` | Show the agent's thought chunks. |  |
| `--allow-always-option` | Also offer the agent's 'allow always' choice in permission prompts (hidden by default). |  |
| `--chat` | Keep one session open for several turns (default with no PROMPT in a terminal). |  |
| `--json` | Stream newline-delimited JSON events. |  |

```sh
agenteng code --agent claude "summarise talk agenteng-london-2026-2 in three bullets"
```

## Environment

| Variable | What it does |
| --- | --- |
| `AGENTENG_OUTPUT=json` | Always print Result JSON, as `--json` does. `AGENTENG_OUTPUT=text` keeps cards on a terminal even in an agent shell. |
| `AGENTENG_NO_INPUT=1` | Never open menus or pickers, as `--no-input` does. |
| `AGENTENG_AGENT` | `1` marks an agent shell (JSON, JSON errors, no prompts); `0` ignores the agent variables below. |
| `AI_AGENT`, `CLAUDECODE`, `CURSOR_AGENT`, `GEMINI_CLI`, `CODEX_SANDBOX`, `OPENCODE`, `COPILOT_CLI`, `ANTIGRAVITY_AGENT` | Set by AI coding agents. They select Result JSON, JSON errors on stderr and no prompts. |
| `AGENTENG_CONFIG_DIR` | Folder for `agenteng code` logs. Default `$XDG_CONFIG_HOME/agenteng`, else `~/.config/agenteng`. |

Installer variables are listed under [installer options](index.md#installer-options).
Server settings are in [`.env.example`](https://github.com/SuperagenticAI/agenteng/blob/main/.env.example).
