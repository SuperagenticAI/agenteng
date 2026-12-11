# Website command verification

Every displayed AgentEng command must be accepted by the CLI. The hero Orchestrator demonstrates `agenteng connect a2a`, `agenteng connect mcp --transport http`, and `agenteng connect acp`, then says “Welcome to AgentEng!”. These protocol commands print usable setup instructions; the animated website panels do not execute a shell or claim live connections.

Run `python scripts/check-website-commands.py WEBSITE_REPO` against a website checkout with Node dependencies installed. It reads public TypeScript literals using the AST, validates them against the actual CLI, and executes public lookup/setup commands. Server loops and coding sessions are parsed without launching them. Dynamic speaker-profile command rendering is covered by the speaker fixture and website tests.

The fixture contains 101 command locations. Tool CI executes each row and requires success. Update it when website commands change.

| Command | Website source (`src/`) |
| --- | --- |
| `agenteng --help` | `components/FAQSection.tsx` |
| `agenteng speakers` | `pages/Agenda.tsx` |
| `agenteng events --city london` | `pages/London.tsx` |
| `agenteng events --city san-francisco` | `pages/SanFrancisco.tsx` |
| `agenteng events --next san-francisco` | `pages/SanFrancisco.tsx` |
| `agenteng events --london --next` | `pages/London.tsx` |
| `agenteng events --london --history` | `pages/London.tsx` |
| `agenteng events --london --latest` | `pages/London.tsx` |
| `agenteng faq --event mongodb-london` | `pages/LondonAgentsInProduction.tsx` |
| `agenteng events --previous` | `components/SFProofBand.tsx` |
| `agenteng agenda --london` | `pages/Agenda.tsx` |
| `agenteng tickets --london` | `components/TicketsSection.tsx` |
| `agenteng sponsors --sf` | `components/SponsorStrip.tsx` |
| `agenteng inspect --speaker samuel-colvin` | `components/SpeakerAgentActions.tsx` |
| `agenteng --themes` | `components/CoreThemesSection.tsx` |
| `agenteng --list-disciplines` | `components/WhatIsAgentEngSection.tsx` |
| `agenteng --list-cities` | `pages/AgentEngineeringHQ.tsx` |
| `agenteng --info` | `components/Footer.tsx` |
| `agenteng whoami --chair` | `components/FounderCLISection.tsx` |
| `agenteng agenda --london` | `components/AgendaPreviewSection.tsx` |
| `agenteng event --london` | `pages/London.tsx` |
| `agenteng speakers` | `components/SpeakersAnnouncedSection.tsx` |
| `agenteng speakers` | `pages/Speakers.tsx` |
| `agenteng venue --london` | `components/VenueSection.tsx` |
| `agenteng agenda --london --topic memory` | `components/ProgramTracksSection.tsx` |
| `agenteng participate` | `components/CTASection.tsx` |
| `agenteng faq --search different` | `components/WhyDifferentSection.tsx` |
| `agenteng hq manifesto` | `components/ManifestoSection.tsx` |
| `agenteng hq mindset` | `components/AgentEngineeringMindsetSection.tsx` |
| `agenteng hq reading` | `components/FurtherReadingSection.tsx` |
| `agenteng hq` | `components/HomeHeroSection.tsx` |
| `agenteng events --sf --next` | `pages/SanFrancisco.tsx` |
| `agenteng events --city san-francisco` | `pages/SanFrancisco.tsx` |
| `agenteng event --london` | `components/HeroSection.tsx` |
| `agenteng hq mindset` | `data/agent-activities.ts` |
| `agenteng tools --discipline memory` | `components/AgentToolingSection.tsx` |
| `agenteng connect cursor` | `components/AgentToolingSection.tsx` |
| `agenteng --agent-to-agent` (runs `agenteng a2a-talks`) | `pages/AgentToAgent.tsx` |
| `agenteng connect a2a` | `components/AgentToolingSection.tsx` |
| `agenteng connect a2a` | `data/agent-activities.ts` |
| `agenteng participate` | `data/agent-activities.ts` |
| `agenteng hq reading` | `data/agent-activities.ts` |
| `agenteng event --london` | `data/agent-activities.ts` |
| `agenteng hq` | `data/agent-activities.ts` |
| `agenteng hq manifesto` | `data/agent-activities.ts` |
| `agenteng tools --discipline eval` | `components/ProgramTracksSection.tsx` |
| `agenteng tools --discipline protocol` | `components/ProgramTracksSection.tsx` |
| `agenteng tools --discipline protocol` | `data/agent-activities.ts` |
| `agenteng tools --discipline code` | `components/ProgramTracksSection.tsx` |
| `agenteng themes` | `components/ProgramTracksSection.tsx` |
| `agenteng themes` | `data/agent-activities.ts` |
| `agenteng agenda --london --topic memory` | `data/agent-activities.ts` |
| `agenteng speakers` | `data/agent-activities.ts` |
| `agenteng speakers` | `data/speaker-stack.ts` |
| `agenteng sponsors --sf` | `data/agent-activities.ts` |
| `agenteng venue --london` | `data/agent-activities.ts` |
| `agenteng connect mcp --transport http` | `data/agent-activities.ts` |
| `agenteng connect acp` | `data/agent-activities.ts` |
| `agenteng about` | `data/agent-activities.ts` |
| `agenteng disciplines` | `data/agent-activities.ts` |
| `agenteng events --london` | `data/agent-activities.ts` |
| `agenteng events --sf` | `data/agent-activities.ts` |
| `agenteng discover` | `data/agent-activities.ts` |
| `agenteng recordings` | `data/agent-activities.ts` |
| `agenteng events --sf --next` | `data/agent-activities.ts` |
| `agenteng event --sf` | `data/agent-activities.ts` |
| `agenteng agenda --london` | `data/agent-activities.ts` |
| `agenteng conduct` | `data/agent-activities.ts` |
| `agenteng tools --discipline harness` | `data/agent-activities.ts` |
| `agenteng talks --event agenteng-london-2026` | `data/agent-activities.ts` |
| `agenteng about --chair` | `data/agent-activities.ts` |
| `agenteng about --organiser` | `data/agent-activities.ts` |
| `agenteng sponsors --london` | `data/agent-activities.ts` |
| `agenteng faq` | `data/agent-activities.ts` |
| `agenteng faq --search recorded` | `data/agent-activities.ts` |
| `agenteng speaker samuel-colvin` | `data/speaker-stack.ts` |
| `agenteng speaker andrey-breslav` | `data/speaker-stack.ts` |
| `agenteng speaker ismail-pelaseyed` | `data/speaker-stack.ts` |
| `agenteng speaker tobie-morgan-hitchcock` | `data/speaker-stack.ts` |
| `agenteng speaker alexander-korchagin` | `data/speaker-stack.ts` |
| `agenteng speaker jon-bratseth` | `data/speaker-stack.ts` |
| `agenteng speaker meryem-arik` | `data/speaker-stack.ts` |
| `agenteng speaker frederic-barthelet` | `data/speaker-stack.ts` |
| `agenteng speaker jocelyn-darcy` | `data/speaker-stack.ts` |
| `agenteng guide --london` | `pages/Guide.tsx` |
| `agenteng event --london` | `pages/London2026.tsx` |
| `agenteng gallery` | `pages/Gallery.tsx` |
| `agenteng event --london` | `pages/AgentEngPage.tsx` |
| `agenteng events --next san-francisco` | `pages/AgentEngPage.tsx` |
| `agenteng speakers` | `pages/AgentEngPage.tsx` |
| `agenteng agenda --london` | `pages/AgentEngPage.tsx` |
| `agenteng guide --london` | `pages/AgentEngPage.tsx` |
| `agenteng a2a-talks` | `pages/AgentEngPage.tsx` |
| `agenteng tools --discipline memory` | `pages/AgentEngPage.tsx` |
| `agenteng connect a2a` | `pages/AgentEngPage.tsx` |
| `agenteng connect mcp --transport http` | `pages/AgentEngPage.tsx` |
| `agenteng connect acp` | `pages/AgentEngPage.tsx` |
| `agenteng --info` | `pages/AgentEngPage.tsx` |
| `agenteng themes` | `pages/SanFranciscoConference.tsx` |
| `agenteng faq --search different` | `pages/SanFranciscoConference.tsx` |
| `agenteng speakers --city san-francisco` | `pages/SanFranciscoConference.tsx` |
| `agenteng events san-francisco --upcoming` | `pages/SanFranciscoConference.tsx` |
| `agenteng events --city san-francisco` | `pages/SanFranciscoConference.tsx` |

`agenteng guide --london` is shown as text on the /london-2026/guide page header, and `agenteng gallery` and `agenteng event --london` on /gallery and /london-2026, so they are listed by hand: the literal scanner only reads string literals, and skips literals that end like a sentence (such as the /agenteng meta description). `components/TicketsSection.tsx` still contains `agenteng tickets --london`, but the homepage no longer renders that section; the command keeps working and now reports the site's fully booked wording. The exporter fails if the homepage renders `TicketsSection` again, so the registration status is reviewed before the next export.

Personal agenda, bookmark, proposal and inbox commands are unsupported. Agenda topic filtering reads published programme text and creates no personal state.

Run `python scripts/check-website-stability.py WEBSITE_REPO` to verify public session/source IDs survive agenda reordering and duplicate IDs are rejected before export.

## Agent-to-Agent (A2A) Talks

`scripts/export-website.mjs` reads `src/data/agentToAgent.ts` (session, title, YouTube ID, tag and duration) and the page copy in `src/pages/AgentToAgent.tsx` (title, intro and the exact disclaimer) into `a2a_talks` in the catalogue, with one `a2a-talks` source. The export fails if the data shape changes. These AI-generated videos are never exported as speakers or sessions; the gallery keeps them as `kind: a2a` rows marked AI-generated, which `agenteng gallery` lists only with `--a2a` or `--city Online`, last, and `agenteng talks` never lists, and general search and chat leave them out unless the question names A2A or Agent-to-Agent.

## Site structure (London 2026 archive, talks, /agenteng)

The site moved the London 2026 conference under `/london-2026`. Catalogue sources and answers use the new URLs:

| Old URL | New URL |
| --- | --- |
| `/speakers` | `/london-2026/speakers` (speaker anchors `#<slug>`) |
| `/agenda` | `/london-2026/agenda` |
| `/guide` | `/london-2026/guide` |
| `/#venue`, `/#agenda`, `/#tickets` | `/london-2026` |
| `/#faq` (London FAQ) | `/london-2026#faq` |
| `/#program` (tracks) | `/london-2026#tracks` |

The homepage still has `#faq` and `#truly-yours`; the old paths redirect on the site. Site main 8cd5a6a renamed the talks page to the gallery: `/talks` and `/talks/<slug>` now redirect to `/gallery` and `/gallery/<slug>`, and the catalogue holds no `/talks` URLs.

Pages mirrored:

| Page | Mirrored by |
| --- | --- |
| `/london-2026` and `/london-2026/speakers`, `/agenda`, `/guide` | events, speakers, agenda, guide |
| `/london-2026/videos` (welcome video `iTV8VSrVJEk`, published talks, lightning talks, Korchagin still coming soon) | `agenteng gallery --city London`, `agenteng recordings` |
| `/london/events/agents-in-production-at-mongodb` | `agenteng event london-mongodb-2026`, `agenteng recordings` |
| `/san-francisco/events/code-engineering-2026` | `agenteng gallery sf-code-engineering-2026-recap` |
| `/gallery` (London and San Francisco tabs) | `agenteng gallery` |
| `/gallery/:slug` | `agenteng gallery <slug>` |
| `/agenteng` (CLI page) | the commands in the table above |

Data files read by `scripts/export-website.mjs`:

- `src/data/talks.ts`: exports `londonVideos` (the London welcome recording, the eight programme talks in `londonRecordingOrder`, then the lightning talks), `sfGallery` (the Code Engineering and Harness Engineering San Francisco event recaps, kind `event-recap`; the Harness recap slug is `sf-harness-engineering-2026-recap`, with the site's `summary`; the site redirects the old `/gallery/sf-harness-engineering-2026-full-event` and `agenteng gallery` still accepts the old slug) and `talks` (both, then the A2A talks). `/gallery` shows `londonVideos` and `sfGallery`. Event recaps are their own kind: they are never labelled as talk recordings, and the Harness Engineering San Francisco sessions do not point to the recap as their recording. Each exported row has a `gallery` tab (`london`, `san-francisco` or `a2a`), slug, title, kind, city, event, speaker, topics, `youtube_id`, `transcript`, `recording_notice`, status, AI-generated flag and its `/gallery/<slug>` URL, with one source each. `talks.ts` builds its rows from other data, so the exporter rebuilds them from the same literals (`londonWelcome`, `londonLightningTalks`, `londonRecordingIds`, `londonRecordingOrder`, `sfRecordings`, agenda, speakers, `sf-code-engineering.ts` and `agentToAgent.ts`) and fails if the exports, the Gallery page or the mapping change. London YouTube IDs are taken from `londonRecordingIds`; a new or removed id, a change to the recording order, a transcript on a London or Code Engineering talk, or a Code Engineering talk gaining a YouTube id, must be mirrored deliberately. Meryem Arik's talk is excluded from `londonVideos` on the site, so it is not a gallery row; it remains in the speaker programme. No transcripts are published today, so none are exported. A2A rows use the `a2a-talks` source kind, so general search leaves them out.
- `codeEngineeringTalks` in `talks.ts` is kept for the San Francisco events page only: the four Code Engineering San Francisco talks have no gallery page, so they are exported with `gallery: null`, status `recording-coming-soon`, and a link to `/san-francisco/events`. The page roster constant is `codeSpeakers` (it was previously `upcomingSpeakers`); the exporter fails if that name or the recap route `/san-francisco/events/code-engineering-2026` disappears.
- `src/data/sf-code-engineering.ts`: roles, companies and links for the Code Engineering San Francisco (27 October 2026) speakers, checked against the SanFrancisco page roster.
- `src/data/events.ts` and `src/data/london-events.ts`: next and previous editions (`site_links.next_event` is Agent Engineering London 2027, 24 February 2027, `/london-2027`; `site_links.previous_event` is London 2026, `/london-2026`), plus each event's `page_url`. `site_links` also holds `/gallery`, `/london-2026/videos`, `/london-2027` and `/san-francisco`. The discovery prompt follows `site_links.next_event`: "What is the next Agent Engineering event in London?", answered with London 2027. San Francisco 2027 is a catalogue event in June 2027 (date TBC), venue to be announced (see below). Past London evenings come from `londonPastEvents`; when a matching `meetups` row exists, the exporter uses that id, day-precision date, venue, recording and (for a first-party page) `page_url`. Agents in Production at MongoDB (`london-mongodb-2026`, 19 November 2026) is a past event with recording `https://www.youtube.com/watch?v=Cn3t7ucLVcE` and page `/london/events/agents-in-production-at-mongodb`. Its FAQs are exported from `londonMongodbFaqs`. The published command `agenteng faq --event mongodb-london` uses the alias `mongodb-london` for that event id. `agenteng events --london --latest` returns this event; `agenteng event --london` still means the London 2026 conference.
- `src/data/london-next-event.ts`: speakers, talks, panel, start and end for the MongoDB evening, picked as literals (the object also has `SITE_URL` fields the exporter must not evaluate). The recording id and date must match `meetups` and `londonPastEvents`, or the export fails.
- `src/data/disciplines.ts`: the site lists 14 disciplines on main (prompt through factory and decision). `agenteng disciplines` (and the site forms `agenteng --themes` and `agenteng --list-disciplines`, plus `agenteng themes --disciplines`) lists them in site order with directory tool counts, plus Frontier Engineering as a curated override (see below). Factory Engineering, Frontier Engineering and Decision Engineering are marked "no tool listings yet". Optional `principles` and `origin` `{label, href}` are mapped when present, and shown in the CLI, JSON, MCP and A2A answers; they are omitted when neither the site nor a curated override supplies them. The committed catalogue is exported from site main, which does not yet list Frontier or Goal Engineering or publish `origin` or `principles`. Goal Engineering remains uncommitted: site PR #20 is still an open draft and #24 does not include it; when the site publishes it, the existing `origin` mapping and "no tool listings yet" path will flow it through. `agenteng themes` stays the four London programme tracks. The tool directory keeps its twelve listed disciplines until tools are attributed to the new ones.
- Frontier Engineering curated override: `scripts/curated/frontier-engineering.json` is hashed into `source_hash` and applied by `scripts/export-website.mjs` when site main does not yet list `id: "frontier"`. The entry is inserted before Decision Engineering. The wording matches draft site PR #24 (`SuperagenticAI/agent-engineering-summit#24`): description and origin are identical to that draft; principles use the draft's sentence-case periods rather than a lowercase semicolon list. The override is retired once the site publishes the same entry (the exporter then prints a note that it is redundant). If the site later publishes a Frontier entry whose text differs, the exporter prefers the site text and prints the differing fields. The override must not contain em dashes, SuperQode, or numeric productivity claims.
  The committed catalogue is exported from site commit `ec2b37e` (the 0.0.30 release reference update) with the London 2027, Frontier and Verification overrides applied. Site main has since moved on; the next export from site main is a separate step that must be reviewed against the London 2027 override.

- Verification Engineering curated discipline: `scripts/curated/verification-engineering.json` is applied by `scripts/export-website.mjs` when the site does not list `id: "verification"`, inserted before Decision, and hashed into `source_hash`. The exporter prints a retire note when the site publishes the same entry and prefers site text when it differs. Optional `principles` from `disciplines.ts` are mapped too. See [VERIFY.md](VERIFY.md).

## London 2027 curated override

The site now publishes Crowne Plaza London Docklands and Wednesday 24 February 2027 for Agent Engineering London 2027, Builders Edition. `scripts/curated/london-2027.json` remains the layered override for venue details, speakers, ticket windows, the Luma link and FAQs, applied by `scripts/export-website.mjs`. The override is hashed into `source_hash`, so a future re-export cannot silently revert it. `expect_site.venue_name` still records Everyman Canary Wharf so the exporter accepts that historical site value and fails on any other venue. London 2026 stays at Everyman.

The override sets:

- Date and title: Wednesday 24 February 2027, Agent Engineering London 2027: Builders Edition, page https://agentengineering.world/ (the site serves London 2027 on its homepage and redirects `/london-2027` there).
- Venue: Crowne Plaza London Docklands, Royal Victoria Dock, Western Gateway, London E16 1AL (51.50847, 0.01990). Travel: next to Royal Victoria DLR, a few minutes' walk to Custom House (Elizabeth line), about a 3 minute walk from ExCeL London (ExCeL as a place is fine; other conference names are not). This replaces Everyman Canary Wharf for 2027 only. London 2026 stays at Everyman, and London 2027 output never mentions Everyman.
- Format: one day, single track, limited spaces (the site publishes capacity as "Limited spaces", so there is no attendee count). Tentative programme 09:00 to 17:00 of 20-minute talks. Talk topics and titles are announcing soon. There is no count of talks.
- Registration is open on Luma at https://luma.com/agentenglondon2027 (`registration_status: open`, `registration_url` set). Three published offers in GBP: Early bird £99 (from 10 December 2026 until 11 January 2027), Regular £199 (from 12 January until 31 January 2027) and Late bird £249 (from 1 February until the event on 24 February 2027). The exporter fails if the site publishes different prices or a different Luma URL. Tickets are not described as VAT inclusive.
- Confirmed speakers: Daniela Petruzalek (Google, Senior Developer Relations Engineer; the existing MongoDB meetup speaker record is reused and linked to both events), Sultan Al Awar (Databricks, Solutions Architect), Sergey Ignatov (JetBrains, Director of Engineering), Xiaowei Zhu (AWS, International Business Development Leader) and David Asamu (LangChain, Engineer, LangGraph Platform). Sergey replaced Nikolai Chisler in December 2026.
- The site FAQs for London 2027 are replaced wholesale by the 10 curated FAQs (including how to register and how to download a Luma invoice or receipt) in the override. Site FAQ edits will not flow through until the override is retired. The site FAQs still carry the stale venue, talk counts and sponsor text, which must not appear in the catalogue or in London 2027 answers.

San Francisco 2027 is not part of this override. It is June 2027 (date TBC), venue to be announced, from the site export.

Drift guards in the exporter (and in `scripts/check-website-stability.py`):

- The export fails if the site date or title no longer matches the override, or if the site venue is neither the stale Everyman name recorded in `expect_site` nor the curated Crowne Plaza name.
- The export fails if the site lists a speaker who is not in the override, or if a shared speaker record disagrees on name, company or role.
- When the site publishes the same venue or the same speakers, the exporter prints a note that that part of the override is redundant and can be retired. Confirm the export, then remove the stale `expect_site` venue, the speaker list or the FAQ replacements from `scripts/curated/london-2027.json` (and this section) once they match.

Do not put talk counts, attendee counts, sponsors, other conference names, or wording such as best, largest or premier into the London 2027 record or answers. Ticket prices and windows are allowed only as the three curated offers above. Tests in `tests/test_london_2027_curated.py` fail if they appear.

## San Francisco events and the 2027 conference

Site main 935f076 moved the San Francisco meetups and events to `/san-francisco/events` (still served by `src/pages/SanFrancisco.tsx`), and `/san-francisco` is now the Agent Engineering San Francisco 2027 conference page. Every San Francisco event card, speaker, session and Code Engineering talk link in the catalogue uses `/san-francisco/events`. The site's `talks.ts` still writes `eventHref: "/san-francisco"` for some of those rows, so the exporter maps it. The Code Engineering event recap uses the site's published event page, `/san-francisco/events/code-engineering-2026`. San Francisco 2027 is exported from `events.ts` and `sf-2027.ts` as `agenteng-sf-2027` in June 2027 (date TBC), venue to be announced; the conference page stays `/san-francisco`. The exporter fails if `/san-francisco/events` stops routing to `SanFrancisco.tsx`, or if the recap route disappears. `agenteng about` lists both the conference and events pages.

The command scanner reads each line of multi-line code blocks (such as the /agenteng examples) as its own command, drops an environment prefix (`AGENTENG_OUTPUT=json`) and anything after a pipe (`| jq`), and skips accessible labels (`aria-label`, `alt`, `title`) and prose. The check runs in a temporary directory, so commands that write files (`agenteng bingo --format html --output bingo.html`) leave the checkout untouched.

## London 2026 team and the general /support page

Site PR #10 (main d39c1c6) moved the London 2026 support content (support options, organiser and supporters) from `src/pages/Sponsors.tsx` (`/support`) to `src/pages/LondonTeam.tsx` (`/london-2026/team`). `/support` is now a short general page. The exporter checks the support option titles and blurbs against `LondonTeam.tsx`, and their sources (`support-refreshments`, `support-after-party`, `support-recording`) use `/london-2026/team`, as does the sponsorship FAQ. Only the general enquiry source (`sponsor-contact`) stays on `/support`, guarded by its mailto link in `Sponsors.tsx`. The chair card with the organiser and associates (`FounderCLISection.tsx`) is rendered on `/agent-engineering-hq`, so the `about` source points there; the exporter fails if it moves. The hero tagline is still read from `HeroSection.tsx`.

Run `python scripts/check-website-commands.py WEBSITE_REPO` after each sync.

## Exporter notes for newer site commits

- The participation policy is read from `public/llms-full.txt` when it exists (the site's `public/llms.txt` is now a short summary) and from `public/llms.txt` on older site commits.
- Meryem Arik asked that her talk not be published. The exporter always omits her recording from the gallery and `/london-2026/videos`, and fails if the site listing no longer excludes her or if a row for her would be exported.
- The literal evaluator now accepts conditional expressions (`a ? b : c`), which the site uses for the ticket FAQ answer.


## London 2027 speaker refresh (11 December 2026)

The announced lineup contains Daniela Petruzalek (Google), Sultan Al Awar
(Databricks), Sergey Ignatov (JetBrains), Xiaowei Zhu (AWS), David Asamu
(LangChain), Alex McLeman (Alibaba Cloud), Mike Darlington (Vercel), and
Dmytro Yaroshenko (Factory). Titles follow the organiser's local website draft;
Alex's AI GTM and Mike's Applied AI Architect titles remain proposed there.
Talk titles are not announced.

The exporter now reads `src/data/london-2027-speakers.ts`, checks its current
confirmed lineup against the curated override, and preserves company URLs,
locations, social links, projects, disciplines and announcement dates. The
shared catalogue powers CLI, REST, MCP, ACP and A2A responses. Discovery HTML,
Event performers and llms.txt derive their speaker lists from that catalogue.

Public website profiles: https://agentengineering.world/london-2027/speakers
Public machine-readable roster: https://agentengineering.world/london-2027-speakers.json

Re-export with `node scripts/export-website.mjs WEBSITE_REPO`. Keep the curated
profiles aligned with the website until the override is retired. Local edits
and a regenerated catalogue do not deploy the hosted protocol services.
