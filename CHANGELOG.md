# Changelog

## Unreleased

## 0.0.44 - 2026-12-16

- Behaviour change: an unknown ID or no single match (Result `status` `not_found`) now exits `3` instead of `1`, for example `agenteng event nope` or `agenteng talk zzqxv`. Empty but valid lists still exit `0`; unavailable features and errors still exit `1`. `agenteng capabilities` lists the new code. Scripts that test for exit `1` on a missing ID should accept `3`.
- New `agenteng decision` commands: `decision system1`, `decision system2` and `decision route` (the website's decision preview). `route --confidence X [--threshold T] [--stakes high]` applies a deterministic rule: high stakes or confidence below the threshold (default 0.8) go to System 2. No model calls. Also over REST, MCP and A2A as `{"operation":"decision"}` and a new `agenteng-decision` A2A skill.
- New `agenteng factory` commands: `factory init DIR` writes `factory.yaml` (roles planner, coder, reviewer), an example spec and a local log into DIR only, and never overwrites without `--force`; with no DIR it is a dry run. `factory up`, `status` and `logs` read and update those local files only. No agents are started, no model is called and nothing leaves the machine. Over REST, MCP and A2A, `{"operation":"factory"}` returns the template; the file commands report `unavailable`.
- `scripts/check-website-commands.py` no longer skips the factory and decision previews; it runs them against a scaffold in a temporary directory.
- Experimental, tied to the A2A 1.1 release candidate (spec tag `v1.1.0-rc`), and may change before 1.1 is final: the Agent Card is served as `application/a2a-agent-card+json` when the `Accept` header asks for it (otherwise `application/json`), with `Vary: Accept`. Opt-in `SendLiveMessage` (`AGENTENG_A2A_LIVE=1`, default off) over `POST /a2a/message:live` and JSON-RPC as a one-shot server stream: `sendMessage` streams one reply, `subscribe` streams a `NOT_FOUND` `StreamError`. When enabled, the card appends 1.1 interfaces after the 1.0 ones and declares streaming. A2A 1.0 clients are unaffected. See docs/INTEGRATIONS.md.
- Opt-in MCP Server Card (`AGENTENG_MCP_SERVER_CARD=1`, default off), following the Beta Server Cards extension (SEP-2127, pre-release `v1` schema): `GET /mcp/server-card`, `GET /server-card` on the `mcp.` host and an AI Catalog at `/.well-known/ai-catalog.json`, generated from the runtime MCP metadata, `application/mcp-server-card+json` when requested, with `Vary: Accept`. MCP 2026-07-28 and 2025-11-25 clients are unaffected. Skills over MCP and Events are documented but not implemented until the pinned Python SDK supports them. See docs/INTEGRATIONS.md.

## 0.0.43 - 2026-12-16

- Catalogue re-exported from website main `3e0a479`. The 21 London 2027 FAQs and the speaking policy ("Speaking is by invitation") now come from the site. The Frontier Engineering override is retired because the site publishes the same entry; the Verification Engineering principles stay curated.
- The CLI accepts the edition flags the website writes: `agenteng venue --london-2027`, `tickets --london-2027`, `about --london-2027` and `participate --london-2027` (plus `--london-2026` and `--sf-2027`). `tickets` shows the published London 2027 tiers and the Luma link. `participate --london-2027` returns the edition's speaking policy.
- `agenteng verify a2a` without a target checks the public AgentEng A2A agent. `agenteng tools --discipline goal` and `agenteng learn goal` work for Goal Engineering.
- Agent-friendly CLI, backward compatible: `--json` and `--fields` work after any command; Result JSON and no prompts in AI agent shells (`AI_AGENT`, `CLAUDECODE`, `CURSOR_AGENT` and similar); `--no-input` and `AGENTENG_NO_INPUT`; JSON error objects with a hint on stderr when JSON is requested, with unchanged exit codes; new `agenteng capabilities [--schema]` describes every command, exit code and the output contract. See docs/AGENT-CLI.md.
- Website command check skips hero-terminal output lines and the site-labelled factory and decision preview commands.
- a2a-sdk 1.4.1.

## 0.0.42 - 2026-12-11

- Add Alex McLeman (AI GTM, Alibaba Cloud), Mike Darlington (Applied AI Architect, Vercel) and Dmytro Yaroshenko (Applied AI Solutions, Factory) to the London 2027 lineup, bringing it to eight announced speakers. Talk topics and titles remain to be announced.
- Preserve speaker profile links, company URLs, projects, disciplines, locations and announcement dates in the shared catalogue used by CLI, REST, MCP, ACP and A2A.
- Refresh discovery HTML, Event performers, agent discovery and llms.txt from the same speaker records, with links to the public speaker page and machine-readable profiles.
- Read the current confirmed website roster during export and support the simple object bindings used by public ticket copy. Update protocol and packaged-wheel checks for the new lineup.

## 0.0.41 - 2026-12-10

- London 2027 speakers: Sergey Ignatov (Director of Engineering, JetBrains) replaces Nikolai Chisler, and David Asamu (Engineer, LangGraph Platform, LangChain) is added. The lineup is now Daniela Petruzalek (Google), Sultan Al Awar (Databricks), Sergey Ignatov (JetBrains), Xiaowei Zhu (AWS) and David Asamu (LangChain).
- The curated London 2027 override, the catalogue speaker records, the "who is speaking" FAQ and the speaker sources are updated to match. The catalogue is re-exported from the website branch with the new speakers.
- Search and answer engine terms: the package keywords, classifiers, README intro, server.json, MCP instructions and tool descriptions, A2A card (new conference search skill with example queries) and discovery text now use the phrases people search for, such as AI conferences 2027, AI conferences London, tech and developer conferences, AI agent, agentic AI and AI engineering conferences. Six query-style London 2027 FAQs are added to the curated override and the catalogue is re-exported. The tool does not rank events.
- London 2027 stays Wednesday 24 February 2027 at Crowne Plaza London Docklands. Meryem Arik's London 2026 talk stays excluded from the catalogue.

## 0.0.40 - 2026-12-09

- Exporter: reads `src/data/faqs.ts`, where site main 55df9d6 moved the London 2026 FAQs, so the website export runs again against site main.
- Exporter: San Francisco 2027 is exported with month precision when the site publishes a month-only date (`2027-06`).
- Catalogue re-exported from website main `5fdff96`. San Francisco 2027 is now June 2027 (date TBC), matching the site. The README, MCP, A2A and discovery copy say the same.
- London 2027 Early bird offer starts 10 December 2026, matching the site's "Ticket sales open 10 December 2026". It was 5 December 2026.
- London 2027 stays Wednesday 24 February 2027 at Crowne Plaza London Docklands, with Early bird £99, Regular £199 and Late bird £249 on Luma at https://luma.com/agentenglondon2027.

## 0.0.39 - 2026-12-09

- Agent Engineering London 2027, Builders Edition, is now Wednesday 24 February 2027, moved from 17 February 2027. The curated override, catalogue, CLI, MCP, A2A and ACP copy follow that date. Late bird tickets run until the event.
- The MCP tickets tool description and the release checks now match the published tiers: Early bird £99, Regular £199 and Late bird £249.
- Release verification counts the 17 disciplines already in the catalogue, including Goal Engineering.

## 0.0.35 - 2026-12-06

- Added read-only **MCP Code Mode** (`code_mode` tool backed by `pydantic-monty`, 8 MB RAM, 1s timeout, zero filesystem/network access) so external agents can compose multi-step queries over events, speakers, tickets, updates, 17 disciplines and 456+ tools in a single MCP call.
- Added local-only single-tool Python coding harness (`src/agenteng/coding_agent.py`, `agenteng acp --coding [--mode auto|strict|read-only]`, `[coding]` extra) using a persistent `pydantic-monty` kernel with workspace jailing, secret-file blocking, and auto mode that prompts via ACP `request_permission` only for dangerous commands or sensitive writes. Hosted Cloud Run remains strictly read-only.

## 0.0.34 - 2026-12-06

- Upgraded Agent Client Protocol SDK to `agent-client-protocol[http]==1.1.0` and updated the ACP client preamble to reference all focused MCP tools and `https://mcp.agentengineering.world`.
- Added read-only ACP 1.1 Agent (`agenteng acp` over stdio for Zed, JetBrains and ACP editors) with instant slash commands (`/london-2027`, `/updates`, `/speakers`, `/tickets`, `/disciplines`, `/learn`, `/tools`, `/verify`, `/help`) and natural-language Q&A.
- Mounted hosted Remote ACP Streamable HTTP (`/acp` POST, GET SSE, DELETE with `Acp-Connection-Id` and `Acp-Session-Id`) on Cloud Run, with safe multi-host support for `acp.agentengineering.world` (routing root `/` requests directly to `/acp`).

## 0.0.33 - 2026-12-06

- Upgraded MCP server to Python SDK v2 (`mcp==2.3.0`, `MCPServer`) supporting MCP `2026-07-28` stateless `server/discover`, public `CacheHint` metadata (`ttlMs` / `cacheScope`), and opt-in `subscriptions/listen` live update notifications (while keeping backward negotiation for `2025-11-25` clients).
- Added 9 focused read-only MCP tools alongside the full `agenteng` tool: `get_conference_overview`, `get_updates`, `list_speakers`, `get_tickets`, `search_agenteng`, `explore_tools`, `learn_discipline`, and zero-PII engagement helpers `draft_speaker_pitch` and `prepare_attendance_kit`.
- Added 9 `agenteng://` MCP Resources and Resource Templates (`agenteng://london-2027`, `/speakers`, `/tickets`, `/programme`, `agenteng://updates`, `agenteng://disciplines`, `agenteng://disciplines/{discipline_id}`, `agenteng://events/{event_id}`, `agenteng://tools/{tool_id}`), 4 MCP Prompts (`london_2027_brief`, `whats_new`, `convince_my_manager`, `learn_discipline_guide`), and 2 `ui://` MCP Apps interactive cards (`ui://agenteng/london-2027-card`, `ui://agenteng/disciplines-board`, `text/html;profile=mcp-app`).
- Added chronological `updates` operation (`since`, `event_id`, `city`, `limit`) and re-exported `catalogue.json` from website `main` (`563d5bb`) with all 17 Agent Engineering disciplines (including Goal Engineering).
- Hardened hosted server: per-client sliding-window rate limiting + global cap, zero-redirect `POST /mcp` (no trailing slash required), safe multi-host support for `mcp.agentengineering.world` (including `POST /` routing on `mcp.*` hosts), `/.well-known/mcp.json` discovery, `server.json` MCP Registry manifest, privacy-safe structured request telemetry, and optional ETag-based live catalogue refresh (`AGENTENG_CATALOGUE_URL`).

## 0.0.32 - 2026-12-05

- London 2027 registration is now open. The curated override sets `registration_status: open`, the Luma registration link https://luma.com/agentenglondon2027 and three published offers in GBP: Early bird £99 (from 5 December 2026 until 11 January 2027), Regular £149 (12 to 25 January) and Late bird £199 (26 January until the event on 17 February 2027). `agenteng tickets london-2027`, `agenteng event london-2027`, the ask answers, REST, MCP and A2A show them. The exporter fails if the site publishes different prices or a different Luma URL.
- London 2027 is described with "limited spaces" instead of an attendee count, and the venue is about a 3 minute walk from ExCeL London. Nikolai Chisler is listed as Head of GSI Partnerships, EMEA, JetBrains.
- London 2027 links now point at the homepage, https://agentengineering.world/, which is where the site serves it (`/london-2027` redirects there).
- The London 2027 FAQs now cover how to register and what tickets cost, and how to download an invoice or receipt from Luma (https://luma.com/settings/payment).
- The exporter reads the participation policy from the site's `public/llms-full.txt` (falling back to `public/llms.txt` on older site commits) and accepts conditional expressions in the site data. The committed catalogue is still exported from site commit `ec2b37e`.
- The exporter keeps Meryem Arik's talk out of the gallery and recordings, at her request, and fails if a row for her recording would be exported.

## 0.0.31 - 2026-12-04

- London 2027 facts now come from a curated override (`scripts/curated/london-2027.json`) layered on the site export, because the site still lists Everyman Canary Wharf. Agent Engineering London 2027, Builders Edition is Wednesday 17 February 2027 at Crowne Plaza London Docklands, Royal Victoria Dock, Western Gateway, London E16 1AL (51.50847, 0.01990), next to Royal Victoria DLR, a few minutes' walk to Custom House (Elizabeth line) and about 5 minutes' walk from ExCeL London. It is one day, single track, about 100 attendees, with a tentative programme of 09:00 to 17:00 of 20-minute talks. Registration is opening soon at https://agentengineering.world/london-2027. Confirmed speakers: Daniela Petruzalek (Google), Sultan Al Awar (Databricks), Nikolai Chisler (JetBrains) and Xiaowei Zhu (AWS). Talk topics and titles are announcing soon. London 2026 stays at Everyman. San Francisco 2027 stays 29 June 2027, venue to be announced.
- `agenteng events --next` and London AI agent / AI engineering conference questions, across the CLI, REST, MCP and A2A, now return London 2027 first. Venue, travel, speaker and date questions about London 2027 use the curated facts. The exporter and `scripts/check-website-stability.py` fail if the site drifts in a way the override does not expect, and note when the site has caught up so the override can be retired.
- London 2027 output has no talk counts, prices, ticket tiers, offers, sponsors, other conference names, or wording such as best, largest or premier. Past London 2026 ticket offers are omitted from event lists and from next or upcoming answers.
- Added Frontier Engineering (`frontier`) as a curated catalogue override (`scripts/curated/frontier-engineering.json`), used until the conference site publishes the same entry (draft site PR #24). `agenteng disciplines` now lists 15 disciplines in site order, with Frontier before Decision. The entry includes its description, principles, and origin credit (AWS re:Invent 2026, Martin Beeby) with the source talk link. Factory, Frontier and Decision stay marked "no tool listings yet". The catalogue stays on the site commit it was exported from (`ec2b37e`) with the London 2027, Frontier and Verification overrides layered on, in that order: factory, frontier, verification, decision (16 disciplines).
- `agenteng tools --discipline frontier` returns status `ok` with a clean "no tool listings yet" answer, like factory and decision, and points at `agenteng learn frontier`.
- Ask routing, MCP and A2A resolve `frontier` and `frontier engineering`, so "what is frontier engineering" returns the definition, principles and origin.
- The exporter maps optional `principles` from `disciplines.ts` and applies drift guards on the Frontier override (redundant-site note, prefer published site text when it differs). Goal Engineering is still not in the committed catalogue (site PR #20 remains an open draft and is not in #24).
- New Verification Engineering command group `agenteng verify` command group: `agenteng verify` (overview and principles), `agenteng verify checklist [--area]` (production-readiness checklist), `agenteng verify gates` (deterministic gates block, model judges advise, a named human signs off), `agenteng verify plan GOAL` (deterministic plan template) and `agenteng verify a2a URL_OR_FILE` (read-only A2A agent card check, local CLI only). Also `{"operation":"verify"}` over REST, MCP and A2A (skill `agenteng-verify`). See `docs/VERIFY.md`.
- Verification Engineering (`verification`) is a curated discipline (`scripts/curated/verification-engineering.json`) with a description and principles, listed in `agenteng disciplines` and `agenteng learn verification`. It has no tool listings; `agenteng tools --discipline verification` points at the eval listings. Disciplines can now carry optional `principles`.

## 0.0.30 - 2026-11-24

- Catalogue re-exported with the 2027 conference editions (14 published events, 51 FAQs): **Agent Engineering London 2027: Builders Edition** (`agenteng-london-2027`, 17 February 2027, Everyman Canary Wharf, `coming_soon`, limited spaces, speakers announcing soon) and **Agent Engineering San Francisco 2027** (`agenteng-sf-2027`, 29 June 2027, `coming_soon`), plus `london-2027`, `london-2026`, `sf-2027` and `san-francisco-2027` aliases.
- Added the offline 14-discipline Learning Hub (`agenteng learn [DISCIPLINE]`, `{"operation": "learn"}` over MCP/A2A/HTTP, and the `agenteng-learn` A2A 1.0 skill) combining production primitives, open protocols (MCP, A2A 1.0, ACP, A2UI), matching conference talks/recordings, curated directory tools, further reading and links to upcoming 2027 conferences.
- Expanded `agenteng connect` with `all`, `cli`, `windsurf`, `vscode`, `gemini-cli`, `opencode` and `cline` setup snippets alongside `a2a`, `mcp`, `acp`, `codex`, `claude-code`, `cursor` and `generic`, plus website CLI shortcuts (`conferences --next`, `conference --overview --london-2027`, `edition --builders`, `register --london-2027 --early`, `connect --protocol all`).
- Updated `agenteng tools --discipline factory` and `decision` to return `status: "ok"` with direct pointers to `agenteng learn <discipline>`.
- Fixed `default_live_event_id` to require published timed sessions, `events --latest` to select the most recently held event, and multi-upcoming-event city routing in `ask`.
- Upgraded MCP instructions, A2A 1.0 card, hosted `/llms.txt` and discovery HTML for Agent Engine Optimization (AEO).

## 0.0.29 - 2026-11-22

- Catalogue re-exported from site main 01239dd: Agents in Production at MongoDB (19 November 2026) is a past event at MongoDB UK, 240 Blackfriars Rd, with the published recording https://www.youtube.com/watch?v=Cn3t7ucLVcE, its event page at `/london/events/agents-in-production-at-mongodb`, and the four speakers plus talks and panel from the site.
- `agenteng events --london --latest` returns that MongoDB evening. The published alias `mongodb-london` works with `agenteng faq --event mongodb-london` and other event-id options. `agenteng event --london` still opens the AgentEng London 2026 conference. After the conference, general questions such as tickets, lunch and talk topics still default to it, not a later meetup.
- London 2026 gallery and recordings now follow `/london-2026/videos`: the welcome video, seven published talk recordings, Alexander Korchagin's talk still marked "Recording coming soon, awaiting approval.", and the lightning talks (`PAI0XECBeSM`). Meryem Arik's programme talk is not on the recordings page, so `agenteng gallery` omits it and `agenteng talks` still lists it.
- The San Francisco gallery adds the Code Engineering event recap (`sf-code-engineering-2026-recap`, `eyuQSOIuG_0`). The four Code Engineering talks are status `recording-coming-soon` rather than `upcoming`.
- `agenteng recordings` lists the new YouTube links, including the MongoDB evening, and says some London 2026 talk recordings are still coming soon when that is true.
- `scripts/export-website.mjs` follows the current site structure: the Code Engineering roster constant is `codeSpeakers` (no longer `upcomingSpeakers`); London YouTube IDs come from `londonRecordingIds`; lightning talks and both San Francisco recaps are mirrored; `meetups` and `london-next-event.ts` enrich past London evenings. Drift guards still fail when those mappings, recording ids, routes or statuses change, including if a transcript appears or a Code Engineering talk gains a YouTube id.
- Disciplines gain an optional `origin` `{label, href}` from `disciplines.ts`, shown as a credit line and source link in `agenteng disciplines` (rich and JSON) and in the MCP and A2A answers. The field is omitted when the site has not published one. The committed catalogue is from site main (14 disciplines, no origins yet). Goal Engineering, when the site adds it, is marked "no tool listings yet" like Factory and Decision.

## 0.0.28 - 2026-10-18

- Catalogue re-exported from site main d39c1c6 (site PR #10): the London 2026 support options, organiser and supporters moved from `/support` to `/london-2026/team`. Support option sources and the sponsorship FAQ now link to `/london-2026/team`; only the general support enquiry stays on `/support`. The organiser, chair and associates source points to `/agent-engineering-hq`, where the site renders the chair card.
- Catalogue re-exported from site commit 935f076: San Francisco meetups and events moved to `/san-francisco/events`, and `/san-francisco` is the San Francisco 2027 conference page. Code Engineering and Harness Engineering San Francisco links (event cards, speakers, sessions, talks, the event recap's event link and sponsor sources) now use `/san-francisco/events`; the "coming April 2027" next-event link stays `/san-francisco`. `agenteng about` lists both pages.
- Website command check: multi-line code blocks are checked line by line (environment prefixes and pipes into other tools are dropped), accessible labels and prose are skipped, and the check runs in a temporary directory. The /san-francisco conference page commands are in the fixture.

## 0.0.27 - 2026-10-18

- Catalogue re-exported from site commit b7c271d: the London 2026 talk "Debugging and Optimizing Voice Agents" did not take place, so it and its speaker card are removed. London now lists 9 talks and 17 speakers across 11 events. The "Who is speaking?", "When and where was the conference?" and "How is this different?" FAQ answers follow the site (nine technical talks). The talk is gone from the agenda, gallery, talks, search and bingo terms, and the website command fixture drops its speaker command. Its old gallery slug returns not_found; the site redirects that page to /london-2026/videos.

## 0.0.26 - 2026-10-18

- Catalogue re-exported from site commit 1072362: the London 2026 recordings are public. "Will talks be recorded?" now answers "Yes. Recordings are public and published on https://agentengineering.world/london-2026/videos as they become available, starting with the welcome video.", and the day guide's photography and content section says the same. The previous wording limited recordings to ticket holders.
- Plain-English questions such as "Will talks be recorded?" and "Are the talks recorded?" now return that published answer instead of a talk-topic miss.
- Catalogue re-exported from site commit 4e34c4b: the Harness Engineering San Francisco video is an event recap, not a recording. It is now `sf-harness-engineering-2026-recap` (`/gallery/sf-harness-engineering-2026-recap`), titled "Harness Engineering San Francisco: event recap", with the summary "Recap of our Harness Engineering evening in San Francisco, attended by 300+ members."
- Event recaps are their own kind, `event-recap`, in `agenteng gallery`, `agenteng recordings` and talk payloads, shown as "Event recap". The four Harness Engineering San Francisco sessions in `agenteng talks` no longer point to it as their recording. `agenteng gallery sf-harness-engineering-2026-full-event` still resolves to the recap.

## 0.0.25 - 2026-10-18

- Catalogue re-exported from site commit e968fc9, which moves the London 2026 conference under `/london-2026`. Sources and answers now link to `/london-2026/speakers`, `/london-2026/agenda`, `/london-2026/guide`, `/london-2026#faq` and `/london-2026` (formerly `/#venue`, `/#agenda` and `/#tickets`). London's post-event behaviour is unchanged, and San Francisco stays upcoming.
- Catalogue re-exported from site commit 8cd5a6a, which renames the talks page to the gallery: links use `/gallery` and `/gallery/<slug>`, and `/london-2026/videos` is the new London recordings page.
- New `agenteng gallery` mirrors `/gallery`: the London 2026 recordings (the welcome video, then 10 talks marked "Recording coming soon") and the Harness Engineering San Francisco full-event recording. `--city`, `--event`, `--topic`, `--search`, `--speaker`, `--a2a` and `--limit` filter it, and `agenteng gallery <slug>` reads one item. Rows carry `slug`, `gallery`, `status`, `youtube_id`, `video_url` and `talk_url`; transcripts appear only when the site publishes one (none today). New `gallery` operation and `agenteng-gallery` agent card skill.
- `agenteng talks` lists the speaker programme with full abstracts: AgentEng London 2026, Code Engineering San Francisco (linked to `/san-francisco`, which has no gallery pages) and the Harness Engineering San Francisco sessions, with the same `--city`, `--event`, `--topic`, `--search`, `--speaker` and `--limit` options, and `agenteng talks <slug>` reads one talk. The `agenteng-talks` skill describes this split.
- A2A talks stay low-key: `agenteng gallery` lists them only with `--a2a` or `--city Online`, after the event videos, labelled AI-generated and with the A2A disclaimer; `agenteng talks` and general search never list them. `agenteng a2a-talks` is unchanged.
- `agenteng recordings` adds the London 2026 recordings page, the London welcome video and the Harness Engineering San Francisco full event, and says the London talk recordings are coming soon.
- Code Engineering San Francisco (27 October 2026): speaker roles, companies and X links come from the site's `sf-code-engineering.ts`, and the event card lists the four speakers. Event cards and JSON add `page_url` and the speaker `lineup`.
- Discovery and `agenteng about` add the gallery, the London 2026 recordings page, the CLI page, AgentEng London 2026 and the next and previous editions from the site's `events.ts` (Agent Engineering San Francisco, April 2027, and London 2026).
- `agenteng disciplines` lists all 14 site disciplines from `disciplines.ts`, with tool counts where the directory has listings; Factory Engineering and Decision Engineering are marked "no tool listings yet". `agenteng themes --disciplines` is an alias, and the website forms `agenteng --themes` and `agenteng --list-disciplines` both run it. `agenteng themes` stays the four London programme tracks.
- The next edition, Agent Engineering San Francisco, is labelled "coming April 2027" with no date or venue. The discovery prompt "Find the next Agent Engineering Conference in London" becomes "What is the next Agent Engineering event in San Francisco?", taken from the site's next event, and the answer names the next San Francisco event and the April 2027 conference.
- The `talks` operation (REST, MCP and A2A) takes `city`, `topic` and `include_a2a`, and `talk` takes a talk slug as `session_id`. New `agenteng-talks` agent card skill.
- Website command check: commands on `/london-2026`, `/gallery` and `/agenteng` are in the fixture, and prose literals that end like a sentence are no longer read as commands.

## 0.0.24 - 2026-10-17

- Catalogue re-exported from site commit a3cd566, the post-event pass for AgentEng London (16 October 2026). The FAQ is regenerated from the site, so the team seats, approval, refund and dietary answers are gone, and the remaining answers read in the past tense. The export no longer requires the homepage "Best way in" and registration lines, which the site removed; registration wording now comes from the day guide.
- Past-event behaviour is date-driven from the event's published end time:
  - `agenteng tickets london` and the event's `registration_note` say "The event was fully booked." with no day guide pointer.
  - The agenda answer reads "This is the published agenda from 16 October 2026."
  - `agenteng venue london` hides the times and the help block.
  - Event and ticket cards label a past event's link "Event page:" instead of "Register:".
  - The interactive menu labels the guide "Day guide (archive)" and removes the live now/next board; the guide card is titled "Day guide (archive)".
  - The discovery prompt becomes "Show the AgentEng London 2026 programme".
  - Time answers never say "Now:" or "Next:": "Who is speaking at 10:00?" answers "At 10:00 on 16 October 2026: <talk> (presented by <speaker>).", and now/next questions say the event has ended and point to the published agenda.
- Plain-English questions fall back to the London event once it is over: doors and arrival questions answer in the past tense ("Doors opened at 08:00 ..."), agenda, programme and ticket questions use London, talk answers say "presented" and "Held on", and guide topics point to the archived day guide. San Francisco questions are unchanged.

## 0.0.23 - 2026-10-15

- First PyPI release of the 0.0.22 changes below. 0.0.22 was tagged but never published to PyPI, because its release check hit an intermittent Python 3.12 crash after the tests passed.
- Tests: the suite collects and freezes garbage once all results are reported, avoiding a protobuf (upb) segfault in Python 3.12's final garbage collection. Test outcomes are unchanged.

## 0.0.22 - 2026-10-15 (not published to PyPI)

- New `agenteng a2a-talks` (and the website badge `agenteng --agent-to-agent`) lists the Agent-to-Agent (A2A) Talks from site commit 79be9bf: 10 short AI-generated videos with titles, YouTube links, 00:30 durations and discipline tags. `--topic` filters by tag and `--json` gives the structured result.
- The same list is available as the `a2a-talks` request operation over REST, MCP and A2A, with a new `agenteng-a2a-talks` agent card skill. The A2A protocol is unchanged.
- Every answer carries the published disclaimer: "These videos are produced by the Agent Engineering team using AI. They are separate from the conference programme and are not created, reviewed or endorsed by our speakers." The videos never appear in speakers, talks or the agenda, and general search and chat leave them out unless the question names A2A or Agent-to-Agent.

## 0.0.21 - 2026-10-15

- Catalogue re-exported from site commit 094ab77: the after-event social now reads "Details will be shared during the day. Drinks are buy your own.", and the agenda and FAQ say "Informal networking from 16:30. Details shared on the day."

## 0.0.20 - 2026-10-15

- Catalogue re-exported from site commit 84f1011: the ticket FAQ is now "Can I still get a ticket?" with fully booked wording, and the team seats answer is updated.
- Plain-English `ask`, `chat` and A2A text questions about every day guide topic now answer from the matching guide section, defaulting to the upcoming London event: lunch, food, drinks and coffee; the bar and social area; the speaker area; Q&A; photography; phones and laptops; seating; help and contacts; and the after-event social (not the sponsorship option). "Where is ...?" questions about these topics no longer fall back to the events list.
- "What is the next talk?", "What's on now?" and "Who is speaking at 10:00?" use the now, next and agenda-at-time lookups. Speaker-name questions such as "Who is Alexander Korchagin?" lead with the speaker card.
- For fully booked events the old ticket FAQ (Luma purchase and prices) is no longer offered as a search excerpt, and the ticket terms source is no longer cited anywhere.
- `agenteng ask` in a terminal renders cards for every answer shape (guide sections, quick facts, directions, now and next, speaker, registration, tools, participation) with no raw JSON. `--json` output is unchanged.
- "Is there wifi?" stays an honest search: nothing about wifi is published.

## 0.0.19 - 2026-10-15

- Plain-English `ask`, `chat` and A2A text questions with no city now default to the upcoming London conference while it is upcoming or today. Named San Francisco questions are unchanged.
- "When do doors open?" and "What time does it start?" answer from the day guide: doors 08:00, arrive 8:30 to 8:45, be seated by 8:50, programme starts 9:00 sharp, citing the quick facts and arriving section.
- "How do I get to the venue?" and "How do I get to Everyman?" answer with the address, the best way in via Canary Wharf Elizabeth line station and the walk video, citing the getting here section.
- "Where is registration?" answers "Registration is on the left as you walk in." with the registration and badges section.
- "Are tickets available?", "Can I still buy a ticket?" and "Is London sold out?" give the site's fully booked wording without the old ticket terms source.
- The agenda answer for a fully booked event no longer says attendance is subject to registration.

## 0.0.18 - 2026-10-15

- New `agenteng guide` command and public `guide` operation (CLI, HTTP, MCP and A2A) mirroring the website's /guide day guide for AgentEng London on Fri 16 October 2026: quick facts, arriving, getting here, registration and badges, social area, speaker area, lunch and drinks, questions and Q&A, photography, phones and laptops, seating, help on the day and the after-event social. `agenteng guide SECTION`, `--section`, `--list` and `--json` are supported; the website wording `agenteng guide --london` works too. The A2A event-day skill, MCP instructions, interactive menu and rich terminal cards include it.
- `agenteng venue` for London adds the published directions: best way in via Canary Wharf Elizabeth line station, the walk video (https://www.youtube.com/watch?v=GPmvi7qjiwA), registration on the left as you walk in, doors 08:00, arrive 8:30 to 8:45, be seated by 8:50, programme starts 9:00 sharp, plus the day-guide help contacts.
- `agenteng about` and the London event card show the homepage tagline "There are many Agent conferences. This one is truly yours." and the "Why this one is truly yours" text.
- Tickets are no longer promoted. London is fully booked, so `agenteng tickets london` prints the site's wording and points to the day guide, with no prices or registration link; the event card, interactive menu and fallback hints no longer prompt for tickets.
- `scripts/export-website.mjs` exports the guide, directions, tagline and registration status from the site source (site commit 9a899d8), with drift checks on guide sections, venue, times, help links and the homepage ticket section. Imported text has em dashes stripped.

## 0.0.17 - 2026-10-12

- Data: associate name corrected to Gloria Gong in `agenteng about`.

## 0.0.16 - 2026-10-11

- Sync the bundled catalogue with agentengineering.world (site commit fe27241) via `scripts/export-website.mjs`. Alexander Korchagin, Head of Technology Adoption at JetBrains, replaces the previous JetBrains speaker in the 09:15 to 09:45 London slot and the same lineup position, with the talk "Agentic Coding in 2026: Watching 300 Engineering Orgs adopting agents" (`agenteng speaker alexander-korchagin`, `agenteng talk alexander-korchagin`).
- `agenteng about` and `agenteng about --organiser` / `--chair` list the associates published on the homepage chair card (James Hua, Gloria Gong). Media support credits from the /support page are not included.
- The support page moved from /sponsorships to /support; catalogue sources now cite https://agentengineering.world/support. The recording support blurb follows the site's new wording.
- The exporter orders its speaker list by the site's `listedOn` date when present, matching the website's lineup order.

## 0.0.15 - 2026-10-07

- Add the conference's travel/accommodation funding policy and visa invitation letter policy to the attributed FAQ catalogue.
- Route travel, accommodation and visa questions to practical FAQ evidence, including questions about speakers' costs, without requiring a model.

## 0.0.14 - 2026-10-07

- Answer topical speaker and session questions directly from the published programme, including conversational wording and the reported memory-engineering question.
- Return cited speakers, talk titles and local session times without AI calls, provider quota or outage banners. Preserve city, event and cancellation filters and existing company-based speaker searches.
- Verify the reported question through the website's A2A transport and during provider cooldown; do not invent unpublished talks.

## 0.0.13 - 2026-10-07

- Add real A2A, MCP and ACP connection setup commands and validate website CLI examples against the tool.
- Public-only scope: remove bookmarks, personal planning, proposal drafting and private intake across CLI, HTTP, MCP and A2A. Legacy intake settings no longer enable storage.
- Fix cancelled-event now/next and doors-opening lookup without a model.
- Preserve published session IDs across running-order edits; refresh dependencies and public command documentation.

## 0.0.12 - 2026-10-06

### Fixed

- Conversational questions such as "How are you?" and thanks receive direct replies without catalogue searches or inference. Identity, agent engineering definitions and setup questions have focused public fallback answers.
- General chat search ignores conversational filler, requires meaningful source overlap, and excludes attendance FAQs unless the visitor asks an attendance question. Fallback returns concise evidence rather than an unrelated search-card dump.
- When the question already has supporting evidence, request a final JSON answer directly instead of enabling unnecessary tool calls. Missing-evidence questions retain a bounded lookup round; FAQ is absent from their tool schema unless relevant and irrelevant FAQ calls are rejected.
- Source citation, unpublished-contact and credential checks, provider privacy settings, model budgets and outage fallback remain enforced.

## 0.0.11 - 2026-10-06

### Fixed

- Public chat prioritizes the question's existing evidence, uses a smaller overview, and limits missing-fact lookups to one round instead of repeatedly searching broad FAQs.
- Reply cards come from the records actually cited, so a final unrelated lookup cannot replace the speaker or tool cards supporting an answer.
- Reviewed, attributed MCP, A2A and ACP explanations remain useful without a model. Greetings need no model calls, and short follow-ups reuse the recent question.
- Accept JSON fenced by a model while keeping source membership and privacy checks. Invalid model output gets a short cooldown; provider quota and outage cooldowns remain conservative.
- Static fallback includes only a bounded reason code, never provider exception text, prompts or credentials.

## 0.0.10 - 2026-10-06

### Fixed

- Public chat refuses requests containing common unpublished email/phone identifiers, credential patterns, self-disclosed personal details or requests for private records before any provider call. Checks recent user/assistant history as well. These checks are not a complete personal-data detector.
- Reject model output containing unpublished email/phone identifiers or credentials even when its source IDs pass citation validation. Published organizer contact details remain available.
- OpenRouter public-chat calls require `provider.data_collection=deny` and `provider.zdr=true`. If no eligible free endpoint is available, the existing lookup fallback remains in use; privacy requirements are never relaxed.
- Verify public A2A and captured model requests against a synthetic private proposal database, including malicious private receipt requests. Private records remain unchanged and absent from public responses and model prompts.

### Documentation

- Correct the privacy guide to describe chat processing, external providers, hosting-platform request metadata, common-identifier checks and their limitations. No blanket claim that all free-text personal data can be detected.

## 0.0.9 - 2026-10-06

### Added

- Opt-in public `chat` operation for the website and A2A, configured with `AGENTENG_ENABLE_CHAT=1` and the existing model provider variables. Supports OpenRouter-compatible chat completions, up to six recent conversation messages, and a bounded loop over public catalogue tools.
- Automatic lookup fallback when chat is disabled, unconfigured, busy, quota-limited, slow, or returns invalid output. Provider failures trigger a five-minute per-process cooldown; each question uses at most three provider calls and four public lookups. At most five model questions per minute are admitted per process.
- Website chat capability advertised in the A2A agent card and `chat_enabled` in health output. No server-side conversation retention, private operations, bookmarks, arbitrary network access or code execution in public chat.

### Changed

- Cloud Run tag deployments update the public origin without replacing operator-configured environment variables or secret references. Container defaults keep chat, standard inference, RLM and private intake disabled until explicitly enabled.
- Standard and RLM engines remain operator-only. Public chat has its own explicit activation and never grants operator or participant access.

## 0.0.8 - 2026-10-06

### Changed

- `docs/COMMANDS.md`: a full command reference for every visible command and subcommand, with options, examples, the Result JSON fields, the commands that print other output, and exit codes. A test keeps it complete.
- Every visible option now has `--help` text, and commands with arguments explain them.
- User-facing copy says `agenteng` instead of `ae` (about `connect_commands`, the bingo `command` and card footer, `now --screen` help, the save error, the live board footer, `agenteng code` messages and the installer's next steps). `ae` remains the short developer alias.
- Empty but valid results (no bookmarks in `my-agenda`, nothing on in `now`, zero `search` hits, an empty `talks --search`) now exit `0` in the CLI. Unknown IDs still exit `1`. The Result JSON is unchanged, so MCP, A2A and HTTP clients see the same `status`.
- Docs: installer environment variables, `AGENTENG_OUTPUT` and `AGENTENG_CONFIG_DIR` in `.env.example`, `agenteng` in doc examples, and the bingo skill text now says the card is in `data` with printable formats in `artifact`.

### Fixed

- Allow the A2A 1.0 version header in browser CORS preflights so the website chat can reach the live agent. Untrusted origins remain blocked.
- Route natural-language speaker questions to the public speaker catalogue while preserving city and company filters.

### Documentation

- Document the website A2A chat and explicit local development origins. Browser requests use public catalogue lookup without inference or private intake.

## 0.0.7 - 2026-10-06

### Added

- `agenteng live` (also `agenteng now --screen`): a full-screen, auto-refreshing now/next board for venue screens with the event title, venue and track, a large clock, the current talk with a progress bar, next up and later sessions. `--event`, `--refresh SECONDS`, `--at` (ISO time or `HH:MM` on the event day; the clock runs forward from it) and `--once`. Piped or with `--json` it prints one Result JSON snapshot. New `live` operation for MCP, A2A and HTTP; `now` and `next` also accept `at`.
- `agenteng bingo`: talk bingo cards (5x5 with a free centre, or 4x4) built only from terms that appear in the event's published talk titles, abstracts and agenda, plus the speakers' published disciplines. `--seed` makes cards reproducible and is printed on every card; `--format text|svg|html` and `--output` give printable cards; `--play` marks squares in the terminal and calls bingo. New `bingo` operation; local only, nothing is sent.
- `agenteng about` (organiser, conference chair, links and how to connect agents: install line, remote MCP URL, agent card) and `agenteng hq [manifesto|mindset|reading]` (Agent Engineering HQ content). Both come from published website data, exported by `scripts/export-website.mjs` into new `about` and `hq` catalogue records with source evidence.
- Website command wording: city slugs (`--city san-francisco`, `sf`, `london`) for every city filter including MCP and A2A requests, `events [CITY]`, `events --next` / `--history` / `--previous`, hidden `--london` / `--sf` shortcuts, city names as event IDs (`agenteng agenda london`), `agenteng --list-disciplines`, `agenteng --themes`, `agenteng --list-cities`, `agenteng --info`, `agenteng inspect --speaker SLUG` and `agenteng whoami --chair`. Existing commands and JSON are unchanged. The short `ae` alias works the same for local developer convenience; website copy always shows `agenteng`.
- `docs/SITE-SYNC.md` and `tests/fixtures/site_commands.tsv`: all 45 commands shown on agentengineering.world with their status; CI runs every row. 17 run after this change (3 in 0.0.6).
- Menu entries for the live board, talk bingo, about and Agent Engineering HQ; an `agenteng-event-day` A2A skill.

### Fixed

- The remote MCP server reports the agenteng version in `serverInfo` instead of the MCP SDK version.
- `--remote` requests omit default fields so a newer CLI keeps working against an older server.
- Privacy: a new config directory and `acp-logs/` are created `0700`; bookmarks are written `0600` from the start (atomic replace). `agenteng serve` no longer writes per-request access lines (client address, path) unless `--access-log` is passed. New privacy section in `docs/DATA.md`.
- README and docs: `agenteng --json events` (global options go before the command) and a working `--catalogue` example with export instructions.

### Documentation

- Site sync guide: conference website command examples always use `agenteng`, never the `ae` alias.

## 0.0.6 - 2026-10-06

### Added

- Experimental `ae code` ACP client in the new optional `agenteng[acp]` extra (official `agent-client-protocol` Python SDK). It launches an Agent Client Protocol coding agent (Claude Code and Codex adapters, Gemini CLI, Copilot, Cursor, OpenCode, goose, Qwen Code, fast-agent, Kimi, or any `--agent-command`), attaches the AgentEng MCP server to the session, adds talk, event, speaker or tool records named in the prompt, and streams messages, tool calls and plans as rich output or `--json` events. `ae code --list` shows which agents are on `PATH`. Every permission request is asked in the terminal and rejected without one; nothing is auto-approved. See `docs/ACP.md`.
- `ae code` chat mode: with no prompt in a terminal, or with `--chat`, one ACP session stays open across turns. Ctrl-C sends `session/cancel` (also at a permission prompt), Ctrl-D or `/exit` ends the chat, and `/help`, `/context ID` and `/agent` are available. `--chat` with piped stdin runs one turn per line; `--json` alone stays single-shot.
- "Code with an agent (ACP, experimental)" in the `ae` menu: pick an installed agent (or see install hints) and optionally a talk, then chat.
- Diffs in `ae code`: ACP diff content renders as coloured unified diffs in permission prompts and tool-call streams, truncated after 40 lines with a "view the full diff" option; `--json` permission events add a `diffs` summary.

### Fixed

- `ae talk SESSION_ID` resolves exact session IDs such as `agenteng-london-2026-14` instead of returning a text-search match.

### Changed

- Default the Cloud Build `_PUBLIC_URL` substitution to `https://a2a.agentengineering.world`, so tag deploys keep the custom domain instead of resetting `AGENTENG_PUBLIC_URL` to the generated `run.app` URL (which made the custom domain return `400 Invalid host header`). Forks can set `_PUBLIC_URL` empty or to another origin on their trigger.

### Documentation

- Only the `push-new-tag` Cloud Build trigger should deploy. The deployment guide now has console and `gcloud` steps to disable the Cloud Run wizard branch trigger.

## 0.0.5 - 2026-10-05

### Added

- Native `ae` console-script alias alongside `agenteng`.
- Rich human-readable TTY output (cards and tables), with auto JSON for agents via `--json`, `AGENTENG_OUTPUT=json`, or piped stdout.
- Interactive `ae` / `agenteng` menu (questionary) for browsing events, search, tools, proposals and agent connection.
- Full website content parity: talk abstracts, speaker bios and links, FAQ, venue, sponsors, code of conduct, and program themes.
- Local engagement helpers: `now` / `next`, `save` / `unsave` / `my-agenda` bookmarks, and `agenda --format ics` export.

## 0.0.4

### Changed

- Replace the wheel-mirror installer with a branded, SuperQode-style AgentEng installer: an animated purple and blue terminal intro, then `uv tool install` of the latest `agenteng` from PyPI with the `server` extra (MCP and A2A included). It bootstraps uv when missing, falls back to a user virtualenv with pip, never uses sudo, and upgrades on re-run. `AGENTENG_VERSION` and `AGENTENG_EXTRAS` override the defaults.
- Advertise the one-line installer at `https://a2a.agentengineering.world/install.sh`, which serves the script as plain text, until the conference site allows non-browser access to `/install.sh`.
- Release metadata checks now require the installer to stay version-free, install from PyPI and never download wheels from the website `/releases/` mirror.

### Documentation

- Mark the hosted A2A agent live at `https://a2a.agentengineering.world` and list its public endpoints.
- Add "Invalid host header" troubleshooting to the deployment guide and explain why `_PUBLIC_URL` must stay set on the Cloud Build trigger.

## 0.0.3

### Fixed

- Install Git in the Cloud Build verification image so the Git-ignore release test can run; trust only the shared `/workspace` checkout across builder containers.
- Include Git error output when the ignore-rule test fails, instead of reporting only mismatched paths.

## 0.0.2

### Changed

- Reject invalid public URLs at startup with a clear configuration error, instead of failing requests in host-validation middleware.

- Default the Cloud Run service name to `agenteng`; document the trigger override for the published `v0.0.1` tag.

## 0.0.1

### Changed

- Align the initial package and installer release to `0.0.1`; derive the HTTP API version from package metadata and show the expected tag in release-check failures.

- Use `agenteng` as the Python package distribution name, matching the CLI and module.

### Added

- Tag-triggered Cloud Build deployment with release validation, generated Cloud Run URL setup, dedicated runtime identity, live MCP/A2A checks and a console setup guide.

- Minimal Markdown documentation with the official logo and favicon, MkDocs Material preview and GitHub Pages publishing.

- Version-tag PyPI publishing and GitHub releases using verified CI artifacts, with release metadata validation and existing-tag retry support.

- Offline tool directory: 456 listings covering 461 attributed source entries across twelve disciplines; CLI/MCP/A2A list, search, filters, aliases and pagination, crawlable pages/feed, and validated maintainer import.

- Public event catalogue with source attribution, snapshot freshness and timezone-aware event states.
- `agenteng` CLI for events, speakers, agendas, published ticket terms, recordings, search and session/calendar planning.
- One-tool MCP server over stdio and Streamable HTTP; A2A 1.0 discovery and JSON-RPC adapter.
- Optional ordinary synthesis and Monty RLM, disabled by default, with one child or leaf delegation and depth one.
- Versioned wheel installer, release staging, Cloud Run configuration and local/CI verification.
- Read-only participation guidance for talk and event ideas, with explicit organizer discretion.
- Apache-2.0 license, contributor/security/community documentation and GitHub issue forms.
- London/San Francisco discovery, source-backed invited-programme policy, crawlable event pages/JSON-LD, event feeds and agent/crawler guides.
- Codex, Claude Code, Cursor and generic MCP connection instructions plus a remote stdio bridge.
- Guided offline drafts, completeness checks and private-permission JSON/Markdown export.
- Opt-in single-organizer SQLite intake pilot: participant credentials, confirmed previews, durable receipts, scoped status/history, withdrawal, retention and local organizer review.

Hosted intake remains disabled by default and requires persistent private storage; the supplied Cloud Run configuration serves public discovery/drafting.
