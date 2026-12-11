#!/usr/bin/env node
// Read public literal data using the TypeScript AST; never execute website code.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const root = path.resolve(process.argv[2] ?? '../agent-engineering-summit');
const output = path.resolve(process.argv[3] ?? 'src/agenteng/data/catalogue.json');
const require = createRequire(path.join(root, 'package.json'));
const ts = require('typescript');
const definitions = new Map();
const values = new Map();
const trees = new Map();
const hash = crypto.createHash('sha256');
function read(file) {
  const text = fs.readFileSync(path.join(root, file), 'utf8');
  hash.update(file).update(text);
  const tree = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true,
    file.endsWith('tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  trees.set(file, tree);
  for (const statement of tree.statements) {
    if (ts.isVariableStatement(statement)) for (const d of statement.declarationList.declarations) {
      if (ts.isIdentifier(d.name) && d.initializer) definitions.set(d.name.text, d.initializer);
      // Public ticket copy uses object destructuring; read it without executing code.
      if (ts.isObjectBindingPattern(d.name) && d.initializer) {
        for (const element of d.name.elements) {
          if (!ts.isIdentifier(element.name) || element.dotDotDotToken || element.initializer) {
            throw new Error('Only simple public object bindings are supported');
          }
          definitions.set(element.name.text, ts.factory.createPropertyAccessExpression(
            d.initializer, element.propertyName ?? element.name
          ));
        }
      }
    }
  }
  return text;
}
function constant(name) {
  if (!values.has(name)) {
    if (!definitions.has(name)) throw new Error(`Unknown public constant: ${name}`);
    values.set(name, evaluate(definitions.get(name)));
  }
  return values.get(name);
}
function evaluate(n) {
  if (ts.isAsExpression(n) || ts.isParenthesizedExpression(n)) return evaluate(n.expression);
  if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) return n.text;
  if (ts.isNumericLiteral(n)) return Number(n.text);
  if (n.kind === ts.SyntaxKind.TrueKeyword) return true;
  if (n.kind === ts.SyntaxKind.FalseKeyword) return false;
  if (n.kind === ts.SyntaxKind.NullKeyword) return null;
  if (ts.isPrefixUnaryExpression(n) && n.operator === ts.SyntaxKind.MinusToken) return -evaluate(n.operand);
  if (ts.isIdentifier(n)) return constant(n.text);
  if (ts.isArrayLiteralExpression(n)) return n.elements.map(evaluate);
  if (ts.isObjectLiteralExpression(n)) return Object.fromEntries(n.properties.map(p => {
    if (!ts.isPropertyAssignment(p)) throw new Error('Non-literal public object');
    return [p.name.text, evaluate(p.initializer)];
  }));
  if (ts.isConditionalExpression(n)) return evaluate(n.condition) ? evaluate(n.whenTrue) : evaluate(n.whenFalse);
  if (ts.isPropertyAccessExpression(n)) return evaluate(n.expression)[n.name.text];
  if (ts.isTemplateExpression(n)) return n.head.text + n.templateSpans.map(
    s => String(evaluate(s.expression)) + s.literal.text).join('');
  if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) &&
      n.expression.name.text === 'join') {
    const array = evaluate(n.expression.expression);
    if (!Array.isArray(array)) throw new Error('join requires literal array');
    return array.join(n.arguments.length ? evaluate(n.arguments[0]) : ',');
  }
  throw new Error(`Unsupported expression in public export: ${ts.SyntaxKind[n.kind]}`);
}
// JSX prose (manifesto, chair card) is read as text nodes only; markup is dropped.
function walk(node, visit) { visit(node); ts.forEachChild(node, child => walk(child, visit)); }
function tagName(n) {
  const open = ts.isJsxElement(n) ? n.openingElement : ts.isJsxSelfClosingElement(n) ? n : null;
  return open ? open.tagName.getText() : null;
}
function jsxText(n) {
  if (ts.isJsxText(n)) return n.text;
  if (ts.isJsxExpression(n)) return n.expression && (ts.isStringLiteral(n.expression) ||
    ts.isNoSubstitutionTemplateLiteral(n.expression)) ? n.expression.text : '';
  if (ts.isJsxElement(n) || ts.isJsxFragment(n)) return n.children.map(jsxText).join('');
  return '';
}
const prose = text => text.replace(/\s+/g, ' ').replace(/\s+([.,;:])/g, '$1').trim();
function jsxTexts(file, tag) {
  const out = [];
  walk(trees.get(file), n => { if (tagName(n) === tag) out.push(prose(jsxText(n))); });
  return out;
}
function jsxAttribute(file, tag, key, keyValue, wanted) {
  let found = null;
  walk(trees.get(file), n => {
    const open = ts.isJsxElement(n) ? n.openingElement : ts.isJsxSelfClosingElement(n) ? n : null;
    if (!open || open.tagName.getText() !== tag) return;
    const attrs = Object.fromEntries(open.attributes.properties.filter(ts.isJsxAttribute)
      .map(a => {
        if (!a.initializer) return null;
        if (ts.isStringLiteral(a.initializer)) return [a.name.getText(), a.initializer.text];
        if (ts.isJsxExpression(a.initializer) && a.initializer.expression) {
          try { return [a.name.getText(), String(evaluate(a.initializer.expression))]; } catch { return null; }
        }
        return null;
      })
      .filter(Boolean));
    if (attrs[key] === keyValue && attrs[wanted]) found = attrs[wanted];
  });
  if (!found) throw new Error(`Missing ${tag} ${key}=${keyValue} in ${file}`);
  return found;
}
// Evaluate only the named literal fields of an array of objects (icons are components).
function pickFields(name, keys) {
  return constant.definitionsOnly(name).elements.map(element => Object.fromEntries(keys.map(key => {
    const prop = element.properties.find(p => ts.isPropertyAssignment(p) && p.name.text === key);
    if (!prop) throw new Error(`Missing ${key} in ${name}`);
    return [key, evaluate(prop.initializer)];
  })));
}
constant.definitionsOnly = name => {
  if (!definitions.has(name)) throw new Error(`Unknown public constant: ${name}`);
  return definitions.get(name);
};
function objectInit(name) {
  let init = constant.definitionsOnly(name);
  while (ts.isAsExpression(init) || ts.isParenthesizedExpression(init)) init = init.expression;
  if (!ts.isObjectLiteralExpression(init)) throw new Error(name + ' is not a literal object');
  return init;
}
function pickObject(name, keys) {
  const init = objectInit(name);
  return Object.fromEntries(keys.map(key => {
    const prop = init.properties.find(p => ts.isPropertyAssignment(p) && p.name.text === key);
    if (!prop) throw new Error(`Missing ${key} in ${name}`);
    return [key, evaluate(prop.initializer)];
  }));
}
function nestedConstant(file, name) {
  let found = null;
  walk(trees.get(file), n => {
    if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name) && n.name.text === name) found = n.initializer;
  });
  if (!found) throw new Error(`Missing ${name} in ${file}`);
  return evaluate(found);
}
function only(rows, test, label) {
  const hits = rows.filter(test);
  if (hits.length !== 1) throw new Error(`Expected one ${label}, found ${hits.length}`);
  return hits[0];
}
read('src/data/agenda.ts');
read('src/data/speakers.ts');
read('src/data/tickets.ts');
read('src/data/london-events.ts');
read('src/data/contact.ts');
read('src/data/venue.ts');
read('src/data/disciplines.ts');
read('src/data/events.ts');
read('src/data/london-2027.ts');
read('src/data/london-2027-speakers.ts');
read('src/data/sf-2027.ts');
read('src/data/london-next-event.ts');
read('src/pages/LondonAgentsInProduction.tsx');
const sfText = read('src/pages/SanFrancisco.tsx');
const routesText = read('src/AppRoutes.tsx');
if (!routesText.includes('<Route path="/san-francisco/events" element={<SanFrancisco />} />')) throw new Error('SF events route drift: SanFrancisco.tsx no longer serves /san-francisco/events');
if (!routesText.includes('path="/london/events/agents-in-production-at-mongodb"')) throw new Error('MongoDB event page route drift');
if (!routesText.includes('path="/san-francisco/events/code-engineering-2026"')) throw new Error('Code Engineering recap route drift');
const sponsorText = read('src/components/SponsorStrip.tsx');
const tracksText = read('src/components/ProgramTracksSection.tsx');
// London 2026 support options, organiser and supporters moved from /support (Sponsors.tsx)
// to /london-2026/team (LondonTeam.tsx) in site PR #10; /support is now a short general page.
const londonTeamPage = read('src/pages/LondonTeam.tsx');
const roster = constant('roster');
values.set('speakers', [...roster].sort((a,b) => (b.listedOn ?? b.announcedOn).localeCompare(a.listedOn ?? a.announcedOn)));
values.set('whoIsSpeakingAnswer', 'The lineup: ' + roster.map(
  s => `${s.name}, ${s.role} at ${s.company}`).join('; ') + '. See the published speakers page.');
read('src/components/FAQSection.tsx');
read('src/data/faqs.ts');
const site = 'https://agentengineering.world';
// SF meetups and events moved to /san-francisco/events (site 935f076); /san-francisco is the 2027 conference page.
const sfEvents = site + '/san-francisco/events';
const londonTeam = site + '/london-2026/team';
const sources = [];
function source(id, url, text, event_id, kind = 'document') {
  sources.push({id, url, text, event_id, kind}); return id;
}
const london = 'agenteng-london-2026';
const londonSource = source(london, site+'/london-2026', 'AgentEng London 2026. 16 October 2026. Everyman Canary Wharf, Crossrail Place, London E14 5AR.', london, 'event');
const ticketSource = source('london-ticket-terms', site+'/london-2026',
  JSON.stringify({offers: constant('tickets'), registration:constant('LUMA_EVENT_URL'), approval:constant('approvalGateBody')}), london, 'tickets');
const nextDay = iso => new Date(Date.parse(iso+'T00:00:00Z') + 86400000).toISOString().slice(0,10);
const offers = Object.values(constant('tickets')).map(v => ({name:v.name,
  amount:v.price,currency:'GBP',valid_from:(v.fromIso ?? v.validFromIso)+'T00:00:00+01:00',
  valid_until:v.untilIso ? nextDay(v.untilIso)+'T00:00:00+01:00' : null,sold_out:!!v.soldOut}));
// The site keeps public/llms.txt short and holds the participation policy in public/llms-full.txt.
// Older site commits carry it in llms.txt, so fall back to that when llms-full.txt is absent.
const participationFile=fs.existsSync(path.join(root,'public/llms-full.txt'))?'public/llms-full.txt':'public/llms.txt';
const participationText=fs.readFileSync(path.join(root,participationFile),'utf8');
hash.update(participationFile).update(participationText);
const invitationPolicy='Speaker applications: the programme is invited; no public CFP for this edition';
if (!participationText.includes(invitationPolicy)) throw new Error('London participation policy changed; review catalogue export');
const policySource=source('london-participation-policy',site+'/'+participationFile.replace('public/',''),
  'AgentEng London 2026. '+invitationPolicy+'.',london,'participation');
// Times and venue come from the website's public calendar. Assert the literals
// used below so a calendar edit cannot silently leave a stale event envelope.
const londonICS=fs.readFileSync(path.join(root,'public/agenteng-london-2026.ics'),'utf8');
hash.update('public/agenteng-london-2026.ics').update(londonICS);
for (const required of ['DTSTART:20261016T070000Z','DTEND:20261016T153000Z',
  'Everyman Canary Wharf', 'Crossrail Place', 'London E14 5AR']) {
  if (!londonICS.includes(required)) throw new Error('London calendar drift: '+required);
}
const calendarSource=source('london-calendar',site+'/agenteng-london-2026.ics',londonICS,london,'calendar');
const venueTour = constant('VENUE_TOUR_URL');
const events = [{id:london,title:'AgentEng London 2026',city:'London',timezone:'Europe/London',
  date:'2026-10-16',venue:'Everyman Canary Wharf, Crossrail Place, London E14 5AR',
  venue_tour_url:venueTour,track:'single',
  start:'2026-10-16T08:00:00+01:00',end:'2026-10-16T16:30:00+01:00',
  registration_url:constant('LUMA_EVENT_URL'),offers,speaker_submission_status:'invited_only',source_ids:[londonSource,ticketSource,calendarSource,policySource]}];
const speakerDisciplines = constant('SPEAKER_DISCIPLINES');
const speakers = roster.map(s => {
  const abstract = s.talk ? [].concat(s.talk.abstract).join('\n\n') : null;
  const projects = (s.projects || []).map(p => ({name:p.name,url:p.url,blurb:p.blurb || ''}));
  const links = s.links ? Object.fromEntries(Object.entries(s.links).filter(([,v]) => v)) : null;
  const location = s.location ? {city:s.location.city || null,country:s.location.country} : null;
  const disciplines = speakerDisciplines[s.slug] || [];
  const id = source('speaker-'+s.slug,site+'/london-2026/speakers#'+s.slug,
    `${s.name}, ${s.role} at ${s.company}. ${s.talk?.title ?? 'Talk not announced'}. ${abstract ?? ''}`,london,'speaker');
  return {id:s.slug,name:s.name,role:s.role,company:s.company,
    company_url:s.companyUrl || null,note:s.note || null,location,links,projects,
    announced_on:s.announcedOn || null,disciplines,event_ids:[london],
    talk_title:s.talk?.title ?? null,abstract,source_ids:[id]};
});
const topics = text => [...new Set(['memory','evaluation','harness','context','security','voice','coding','mcp','acp','inference']
  .filter(t => text.toLowerCase().includes(t === 'evaluation' ? 'eval' : t)))];
const agendaIds = new Set();
const sessions = constant('agenda').map(s => {
  if (typeof s.id !== 'string' || !s.id.startsWith(london+'-') || agendaIds.has(s.id)) {
    throw new Error('Every agenda slot requires a unique, stable public id scoped to the London event');
  }
  agendaIds.add(s.id);
  const speaker = speakers.find(p => p.id === s.speakerSlug);
  const id = source(`london-session-${s.id.slice(london.length+1)}`,site+'/london-2026/agenda',
    `${s.time} ${s.title}. ${speaker?.name ?? ''}. ${speaker?.abstract ?? s.note ?? ''}`,london,'session');
  return {id:s.id,event_id:london,title:s.title,kind:s.kind,
    start:`2026-10-16T${s.time}:00+01:00`,end:s.end ? `2026-10-16T${s.end}:00+01:00` : null,
    speaker_id:s.speakerSlug ?? null,topics:topics(s.title+' '+(speaker?.abstract ?? '')),source_ids:[id]};
});
const months = Object.fromEntries(['January','February','March','April','May','June','July','August','September','October','November','December'].map((m,i)=>[m,String(i+1).padStart(2,'0')]));
const slug = text => text.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
const meetups = constant('meetups');
const londonNext = pickObject('londonNextEvent', ['title', 'start', 'end', 'youtubeId', 'pagePath', 'speakers', 'talks', 'panel']);
for (const e of constant('londonPastEvents')) {
  const [month, year] = e.date.split(' ');
  const meetup = meetups.find(m => m.title === e.title && m.city === 'London');
  const id = meetup?.id ?? ('london-' + slug(e.title));
  const date = meetup?.date ?? `${year}-${months[month]}`;
  const date_precision = meetup?.date ? 'day' : 'month';
  const venue = meetup?.venue ?? e.venue;
  const videoId = meetup?.youtubeId ?? e.videoId;
  const page = meetup && !meetup.external ? site + meetup.href : site + '/london';
  if (meetup?.youtubeId && e.videoId && meetup.youtubeId !== e.videoId) {
    throw new Error('London meetup recording drift: ' + e.title);
  }
  if (meetup?.date && meetup.date.slice(0, 7) !== `${year}-${months[month]}`) {
    throw new Error('London meetup date drift: ' + e.title);
  }
  const ref = source(id, page, `${e.title}. ${meetup?.when ?? e.date}. ${venue}.`, id, 'event');
  const event = {id, title:e.title, city:'London', timezone:'Europe/London', date,
    date_precision, venue, page_url:page, registration_url:e.luma ?? e.meetup ?? null,
    recording_url:videoId ? `https://www.youtube.com/watch?v=${videoId}` : null, source_ids:[ref]};
  if (londonNext.title === e.title) {
    if ((londonNext.youtubeId || videoId) && londonNext.youtubeId !== videoId) {
      throw new Error('london-next-event recording drift: ' + e.title);
    }
    if (meetup?.date && londonNext.start.slice(0, 10) !== meetup.date) {
      throw new Error('london-next-event date drift: ' + e.title);
    }
    event.start = londonNext.start;
    event.end = londonNext.end;
  }
  events.push(event);
}
const nextLondonEvent = events.find(e => e.title === londonNext.title);
if (!nextLondonEvent || !nextLondonEvent.recording_url) {
  throw new Error('london-next-event.ts has no matching past London event with a recording: ' + londonNext.title);
}
for (const s of londonNext.speakers) {
  const sid = slug(s.name);
  const collision = speakers.find(p => p.id === sid && !p.event_ids.includes(nextLondonEvent.id));
  if (collision) throw new Error('Speaker id collision: ' + sid);
  const sr = source(nextLondonEvent.id + '-' + sid, nextLondonEvent.page_url,
    `${s.name}, ${s.role}.`, nextLondonEvent.id, 'speaker');
  speakers.push({id:sid, name:s.name, role:s.jobTitle || s.role, company:s.organization,
    company_url:s.organizationUrl || null,
    links:s.href ? {linkedin:s.href} : null,
    event_ids:[nextLondonEvent.id], talk_title:null, source_ids:[sr]});
}
for (const [i, t] of londonNext.talks.entries()) {
  const primary = slug(t.speakers[0]);
  const sr = source(nextLondonEvent.id + '-talk-' + i, nextLondonEvent.page_url,
    `${t.title}. ${t.speakers.join(', ')}, ${t.org}. ${t.abstract}`, nextLondonEvent.id, 'session');
  sessions.push({id:nextLondonEvent.id + '-talk-' + i, event_id:nextLondonEvent.id, title:t.title,
    kind:'talk', start:t.start, end:t.end, speaker_id:primary,
    topics:topics(t.title + ' ' + t.abstract), source_ids:[sr]});
  for (const name of t.speakers) {
    const sp = speakers.find(p => p.id === slug(name) && p.event_ids.includes(nextLondonEvent.id));
    if (sp) sp.talk_title = t.title;
  }
}
if (londonNext.panel) {
  const panel = londonNext.panel;
  const sr = source(nextLondonEvent.id + '-panel', nextLondonEvent.page_url,
    `${panel.title}. ${panel.description}`, nextLondonEvent.id, 'session');
  sessions.push({id:nextLondonEvent.id + '-panel', event_id:nextLondonEvent.id, title:panel.title,
    kind:'panel', start:panel.start, end:panel.end, speaker_id:null,
    topics:topics(panel.title + ' ' + panel.description), source_ids:[sr]});
}
// Inline SF metadata is verified against the public page; fail on source drift.
for (const e of [
  {id:'sf-code-engineering-2026',title:'Code Engineering: From Coding Agents to Software Factories',date:'2026-10-27',marker:'27 October 2026',registration:'https://luma.com/cico2dxy',roster:'codeSpeakers',start:'2026-10-27T18:00:00-07:00'},
  {id:'sf-harness-engineering-2026',title:'Harness Engineering: State of the Art in Agent Harnesses',date:'2026-07-03',marker:'3 July 2026',registration:'https://luma.com/rtd0f6ka',roster:'sfSpeakers'},
]) {
  const venue='AWS Builder Loft, 525 Market St, San Francisco';
  for (const required of [e.title,e.marker,e.registration,venue,...(e.start ? ['6:00 PM'] : [])]) if (!sfText.includes(required)) throw new Error('SF source drift: '+required);
  const ref=source(e.id,sfEvents,`${e.title}. ${e.marker}. ${venue}.`,e.id,'event');
  events.push({id:e.id,title:e.title,city:'San Francisco',timezone:'America/Los_Angeles',date:e.date,
    venue,start:e.start ?? null,registration_url:e.registration,source_ids:[ref]});
  for (const [i,s] of constant(e.roster).entries()) {
    const sid=slug(s.name); const sr=source(e.id+'-'+sid,sfEvents,`${s.name}, ${s.org}. ${s.talk}`,e.id,'speaker');
    speakers.push({id:sid,name:s.name,company:s.org,event_ids:[e.id],talk_title:s.talk,source_ids:[sr]});
    sessions.push({id:e.id+'-'+i,event_id:e.id,title:s.talk,kind:'talk',speaker_id:sid,topics:topics(s.talk),source_ids:[sr]});
  }
}
const faqs = constant('faqs').map((f,i) => {
  const sid = source('faq-'+i,site+'/london-2026#faq',f.question+'\n'+f.answer,london,'faq');
  return {id:'faq-'+i,question:f.question,answer:f.answer,event_id:london,source_ids:[sid]};
});
const conductAnswer = faqs.find(f => /code of conduct/i.test(f.question))?.answer
  || 'Read the code of conduct at https://agentengineering.world/code-of-conduct';
const conductSource = source('code-of-conduct',site+'/code-of-conduct',conductAnswer,london,'conduct');
const themes = [
  {id:'agent-optimization',title:'Agent Optimization',command:'optimize',
    description:'Automatically optimize agents across all layers: prompts, RAG, protocols, memory, and context.'},
  {id:'agent-experience',title:'Agent Experience (AX)',command:'design-ax',
    description:'Designing machine-readable interfaces, environments, and feedback loops that shape Agent Experience.'},
  {id:'agentic-coding',title:'Agentic Coding',command:'future-code',
    description:'How software development evolves as agents become first-class contributors to the SDLC.'},
  {id:'agentic-business-models',title:'Agentic Business Models',command:'business-models',
    description:'Defining the business models for agentic AI. Does SaaS still work, or is FDE the only way forward? Explore and share business models.'},
];
for (const theme of themes) {
  if (!tracksText.includes(theme.title) || !tracksText.includes(theme.description)) {
    throw new Error('Program theme drift: '+theme.id);
  }
  source('theme-'+theme.id,site+'/london-2026#tracks',theme.title+'\n'+theme.description,london,'theme');
}
const sponsors = [
  {id:'arize-ai',name:'Arize AI',url:'https://arize.com',city:'San Francisco',
    blurb:'AI observability and evaluation for agents in production.'},
  {id:'cocoindex',name:'CocoIndex',url:'https://cocoindex.io',city:'San Francisco',
    blurb:'Open-source data indexing that keeps agent context fresh.'},
];
for (const sponsor of sponsors) {
  if (!sponsorText.includes(sponsor.name) || !sponsorText.includes(sponsor.url) || !sponsorText.includes(sponsor.blurb)) {
    throw new Error('Sponsor drift: '+sponsor.id);
  }
  source('sponsor-'+sponsor.id,sfEvents,sponsor.name+'. '+sponsor.blurb,null,'sponsor');
}
const support_options = [
  {id:'refreshments',title:'Refreshments',
    blurb:'Help with arrival tea and pastries or lunch. A warm, practical way to be present without a trade-show package.'},
  {id:'after-party',title:'After-party / drinks',
    blurb:'Support an evening gathering after the talks, if we run one. Ideal for hallway conversations and informal recognition.'},
  {id:'recording',title:'Recording support',
    blurb:'A professional videographer already records the talks. Help fund editing and publishing them, with credit on the released recordings and related posts.'},
];
for (const option of support_options) {
  if (!londonTeamPage.includes(option.title) || !londonTeamPage.includes(option.blurb)) {
    throw new Error('Support option drift: '+option.id);
  }
  source('support-'+option.id,londonTeam,option.title+'\n'+option.blurb,london,'sponsorship');
}
source('hq',site+'/agent-engineering-hq','Agent Engineering HQ organises practitioner events on building, evaluating and operating production AI agents, with communities in San Francisco and London.',null);
source('contact',site+'/',`Public organiser contact: ${constant('ORGANISER_EMAIL')}`,null);
// The general /support page (Sponsors.tsx) keeps the support enquiry email.
if (!read('src/pages/Sponsors.tsx').includes('href={`mailto:${EMAIL}')) throw new Error('/support enquiry drift');
source('sponsor-contact',site+'/support',`Sponsorship enquiry: ${constant('ORGANISER_EMAIL')}`,null,'sponsorship');
// Agent Engineering HQ page content and the published organiser card.
read('src/pages/AgentEngineeringHQ.tsx');
read('src/components/ManifestoSection.tsx');
read('src/components/AgentEngineeringMindsetSection.tsx');
read('src/components/FurtherReadingSection.tsx');
read('src/components/WhatIsAgentEngSection.tsx');
read('src/components/FounderCLISection.tsx');
const hqUrl = site+'/agent-engineering-hq';
const manifesto = jsxTexts('src/components/ManifestoSection.tsx', 'p');
if (manifesto.length !== 5 || !manifesto[0].startsWith('Agents are not features')) throw new Error('Manifesto drift');
const mindset = pickFields('mindsetPrinciples', ['title', 'description']);
if (mindset.length < 1) throw new Error('Mindset drift');
const further_reading = constant('readings').map(r => ({title:r.title, date:r.date, url:r.link}));
const readingIntro = only(jsxTexts('src/components/FurtherReadingSection.tsx', 'p'),
  t => t.startsWith('Agent Engineering surfaced'), 'further reading intro');
const hqSummary = jsxAttribute('src/pages/AgentEngineeringHQ.tsx', 'meta', 'property', 'og:description', 'content');
const citiesText = only(jsxTexts('src/pages/AgentEngineeringHQ.tsx', 'p'),
  t => t.startsWith('Agent Engineering HQ runs San Francisco'), 'cities paragraph');
const hqSources = {
  manifesto: source('hq-manifesto', hqUrl+'#manifesto', manifesto.join('\n\n'), null, 'hq'),
  mindset: source('hq-mindset', hqUrl+'#mindset', mindset.map(m => m.title+': '+m.description).join('\n'), null, 'hq'),
  reading: source('hq-further-reading', hqUrl, further_reading.map(r => `${r.date} ${r.title} ${r.url}`).join('\n'), null, 'hq'),
};
const hq_content = {url:hqUrl, summary:hqSummary, cities:citiesText, manifesto, mindset,
  further_reading_intro:readingIntro, further_reading, source_ids:Object.values(hqSources)};
const definition = only(jsxTexts('src/components/WhatIsAgentEngSection.tsx', 'p'),
  t => t.startsWith('Agent Engineering is the discipline'), 'definition');
const founder = 'src/components/FounderCLISection.tsx';
const chairName = only(jsxTexts(founder, 'h3'), t => /^\[ .+ \]$/.test(t), 'chair name').slice(2, -2);
const chairTitle = only(jsxTexts(founder, 'p'), t => t.startsWith('Conference Chair'), 'chair title');
const chairBio = only(jsxTexts(founder, 'div'), t => t.startsWith('Building the bridge'), 'chair bio');
const organiserName = only(jsxTexts(founder, 'p'), t => t === 'Superagentic AI', 'organiser name');
const organiserBlurb = only(jsxTexts(founder, 'p'), t => t.startsWith('Advancing the Agent Engineering'), 'organiser blurb');
const chairLinks = nestedConstant(founder, 'links');
const organiserUrl = only(chairLinks, l => l.label === organiserName, 'organiser link').url;
// Associates are published on the chair card (FounderCLISection), which the site now
// renders on /agent-engineering-hq; the London organiser and supporters are on /london-2026/team.
const associatesText = fs.readFileSync(path.join(root, founder), 'utf8');
const associateMatches = [];
walk(trees.get(founder), n => {
  if (!ts.isArrayLiteralExpression(n) || !n.elements.length) return;
  if (!n.elements.every(e => ts.isObjectLiteralExpression(e))) return;
  const rows = evaluate(n);
  if (rows.every(r => Object.keys(r).join() === 'name,url' && r.url.startsWith('https://www.linkedin.com/'))) {
    associateMatches.push(...rows.map(r => ({name:r.name, url:r.url})));
  }
});
if (!associatesText.includes('associates') || associateMatches.length < 1) throw new Error('Associates drift');
if (!read('src/pages/AgentEngineeringHQ.tsx').includes('<FounderCLISection />')) throw new Error('Chair card moved off /agent-engineering-hq');
const aboutSource = source('about', hqUrl, [definition, `Organised by ${organiserName}: ${organiserBlurb}`,
  `${chairName}, ${chairTitle}. ${chairBio}`,
  `Associates: ${associateMatches.map(a => a.name).join(', ')}`].join('\n'), null, 'about');
const about = {definition, organiser:{name:organiserName, url:organiserUrl, blurb:organiserBlurb},
  chair:{name:chairName, title:chairTitle, bio:chairBio, links:chairLinks.map(l => ({label:l.label, url:l.url}))},
  associates:associateMatches,
  contact_email:constant('ORGANISER_EMAIL'), source_ids:[aboutSource]};
// Event-day guide (/guide), hero tagline, the "truly yours" block and venue
// directions. JSX prose only; links come from literal href/label pairs.
const clean = text => text.replace(/\s*\u2014\s*/g, ', ').replace(/\u2013/g, '-')
  .replace(/&amp;/g, '&').replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ').replace(/\s+([.,;:])/g, '$1').trim();

for (const [i, f] of constant('londonMongodbFaqs').entries()) {
  const sid = source('mongodb-faq-' + i, nextLondonEvent.page_url + '#faq',
    f.question + '\n' + f.answer, nextLondonEvent.id, 'faq');
  faqs.push({id:'mongodb-faq-' + i, question:clean(f.question), answer:clean(f.answer),
    event_id:nextLondonEvent.id, source_ids:[sid]});
}
const guideFile = 'src/pages/Guide.tsx';
read(guideFile);
read('src/lib/event-day.ts');
read('src/components/HeroSection.tsx');
read('src/components/WhyDifferentSection.tsx');
read('src/components/VenueSection.tsx');
read('src/components/VenueWalkVideo.tsx');
read('src/pages/Agenda.tsx');
const indexText = read('src/pages/Index.tsx');
function declaration(file, name) {
  let found = null;
  walk(trees.get(file), n => {
    if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name) && n.name.text === name) found = n.initializer;
  });
  if (!found) throw new Error(`Missing ${name} in ${file}`);
  return found;
}
// Text of a JSX node; ext(href, label) calls contribute their label and a link.
function richText(n, links) {
  if (ts.isJsxText(n)) return n.text;
  if (ts.isJsxExpression(n)) {
    const e = n.expression;
    if (!e) return '';
    if (ts.isStringLiteral(e) || ts.isNoSubstitutionTemplateLiteral(e)) return e.text;
    if (ts.isCallExpression(e) && ts.isIdentifier(e.expression) && e.expression.text === 'ext') {
      const [href, label] = e.arguments.map(evaluate);
      links.push({label, url: href, at: null});
      return '\u0000' + (links.length - 1) + '\u0000' + label;
    }
    return '';
  }
  if (ts.isJsxElement(n) || ts.isJsxFragment(n)) return n.children.map(c => richText(c, links)).join('');
  return '';
}
const guideSections = declaration(guideFile, 'sections').elements.map(element => {
  const prop = key => element.properties.find(p => ts.isPropertyAssignment(p) && p.name.text === key);
  const id = evaluate(prop('id').initializer);
  const title = evaluate(prop('title').initializer);
  const paragraphs = [];
  const links = [];
  walk(prop('body').initializer, n => {
    if (tagName(n) !== 'p') return;
    const raw = richText(n, links);
    // Attribute each link to the last "<Name> on" before it ("Shashi on X or LinkedIn").
    let owner = null;
    raw.split(/\u0000(\d+)\u0000/).forEach((part, i, parts) => {
      if (i % 2) { links[Number(part)].owner = owner; return; }
      const hits = [...part.replace(/[\u0000\d]/g, '').matchAll(/([A-Z][\w.]+) on\s*$|([A-Z][\w.]+) on\b/g)];
      if (hits.length) { const h = hits[hits.length - 1]; owner = h[1] || h[2]; }
    });
    paragraphs.push(clean(raw.replace(/\u0000\d+\u0000/g, '')));
  });
  if (!id || !title || !paragraphs.length) throw new Error('Guide section drift: ' + id);
  return {id, title: clean(title), paragraphs,
    links: links.map(l => ({label: l.owner ? `${l.owner} on ${l.label}` : l.label, url: l.url}))};
});
const expectedGuide = ['arriving','getting-here','registration','social-area','speaker-area','lunch',
  'qna','photography','phones','seating','help','after'];
if (guideSections.map(s => s.id).join() !== expectedGuide.join()) {
  throw new Error('Guide sections changed: ' + guideSections.map(s => s.id).join());
}
const guideFacts = evaluate(declaration(guideFile, 'facts')).map(f => ({label: clean(f.label), value: clean(f.value)}));
const fact = label => only(guideFacts, f => f.label === label, 'guide fact '+label).value;
const guideVenue = fact('Venue');
if (guideVenue !== events[0].venue) throw new Error('Guide venue drift: ' + guideVenue);
const walkUrl = evaluate(declaration('src/components/VenueWalkVideo.tsx', 'WATCH_URL'));
if (!/^https:\/\/www\.youtube\.com\/watch\?v=[\w-]+$/.test(walkUrl)) throw new Error('Walk video drift');
const walkText = fs.readFileSync(path.join(root, 'src/components/VenueWalkVideo.tsx'), 'utf8');
const walkLabel = (walkText.match(/aria-label="Play video: ([^"]+)"/) || [])[1];
if (!walkLabel) throw new Error('Walk video label drift');
guideSections.find(s => s.id === 'getting-here').links.push({label: clean(walkLabel.replace(/^./, c => c.toUpperCase())), url: walkUrl});
const agendaLine = only(jsxTexts('src/pages/Agenda.tsx', 'p'), t => /please be seated by/.test(t), 'agenda seated line');
const seatedBy = (agendaLine.match(/please be seated by (\d{1,2}:\d{2})/) || [])[1];
if (!seatedBy) throw new Error('Seated-by drift');
const section = id => only(guideSections, s => s.id === id, 'guide section '+id);
const firstSentence = text => clean(text).match(/^.*?\.(?=\s|$)/)[0];
const venueParas = jsxTexts('src/components/VenueSection.tsx', 'p').map(clean);
// After the event the homepage venue block dropped its "Best way in" and
// registration lines; the guide keeps the registration wording.
const bestWayPara = venueParas.filter(t => t.startsWith('Best way in:'));
if (bestWayPara.length > 1) throw new Error('Expected at most one best way in');
const bestWay = bestWayPara.length ? bestWayPara[0].replace(/^Best way in:\s*/, '') : null;
const venueRegPara = venueParas.filter(t => t.startsWith('Registration is on the left'));
const venueRegistration = firstSentence(venueRegPara.length ? venueRegPara[0] : section('registration').paragraphs[0]);
const venueGetting = only(pickFields('venueDetails', ['title', 'detail']), d => d.title === 'Getting There', 'getting there').detail;
const helpSection = section('help');
const onSiteSentence = firstSentence(helpSection.paragraphs[0]);
const onSite = (onSiteSentence.match(/^Find (.+)\.$/) || [])[1];
if (!onSite) throw new Error('Help drift');
const associatesOnSite = (section('registration').paragraphs.join(' ').match(/([A-Z]\w+(?:, [A-Z]\w+)*) \(our Associates\)/) || [])[1];
if (!associatesOnSite) throw new Error('Associates on site drift');
const helpContacts = {
  on_site: onSite.split(/, | or /).map(name => name.replace(/^the /, '')).map(name => ({
    name: name.replace(/^./, c => c.toUpperCase()),
    role: associatesOnSite.split(', ').includes(name) ? 'Associate' : null})),
  online: helpSection.links,
};
for (const want of ['https://x.com/Shashikant86', 'https://www.linkedin.com/in/shashikantjagtap',
  'https://x.com/AgentEngHQ', 'https://www.linkedin.com/company/agent-engineering-hq/']) {
  if (!helpContacts.online.some(l => l.url === want)) throw new Error('Help contact drift: ' + want);
}
// heroLead(phase): phase === "today" ? A : phase === "after" ? B : ... : default.
const heroLead = {};
let cond = declaration('src/lib/event-day.ts', 'heroLead').body;
while (ts.isConditionalExpression(cond)) {
  heroLead[cond.condition.right.text] = clean(cond.whenTrue.text);
  cond = cond.whenFalse;
}
heroLead.before = clean(cond.text);
if (Object.keys(heroLead).sort().join() !== 'after,before,eve,today') throw new Error('heroLead drift');
const tagline = clean(only(jsxTexts('src/components/HeroSection.tsx', 'span'),
  t => t.startsWith('There are many Agent conferences'), 'hero tagline'));
if (tagline !== 'There are many Agent conferences. This one is truly yours.') throw new Error('Tagline drift: ' + tagline);
const guideIntro = clean(only(jsxTexts(guideFile, 'p'), t => t.startsWith(tagline), 'guide intro'));
const trulyTitle = clean(only(jsxTexts('src/components/WhyDifferentSection.tsx', 'h3'),
  t => t.startsWith('Why this one is'), 'truly yours title'));
const trulyText = clean(only(jsxTexts('src/components/WhyDifferentSection.tsx', 'p'),
  t => t.startsWith('Most agent conferences'), 'truly yours text'));
const seating = section('seating').paragraphs[0];
const fullyBooked = firstSentence(seating);
if (!/fully booked/.test(fullyBooked)) throw new Error('Registration status drift: ' + fullyBooked);
if (/<TicketsSection\b/.test(indexText)) throw new Error('Homepage promotes tickets again; review registration status');
const guideUrl = site + '/london-2026/guide';
const guideSourceIds = [
  source('guide', guideUrl, [guideIntro, ...guideFacts.map(f => `${f.label}: ${f.value}`)].join('\n'), london, 'guide'),
  ...guideSections.map(s => source('guide-' + s.id, guideUrl + '#' + s.id,
    s.title + '\n' + s.paragraphs.join('\n'), london, 'guide')),
];
const venueSource = source('london-venue-directions', site + '/london-2026',
  [...(bestWay ? [`Best way in: ${bestWay}`] : []), venueGetting, venueRegistration, `Walk video: ${walkUrl}`].join('\n'), london, 'venue');
const taglineSource = source('truly-yours', site + '/#truly-yours',
  [tagline, trulyTitle, trulyText].join('\n'), london, 'about');
const guide = {event_id: london, url: guideUrl, title: clean(evaluate(declaration(guideFile, 'TITLE'))),
  description: clean(evaluate(declaration(guideFile, 'DESCRIPTION'))), intro: guideIntro,
  hero_lead: heroLead, facts: [...guideFacts.slice(0, 4), {label: 'Be seated by', value: seatedBy}, ...guideFacts.slice(4)],
  sections: guideSections, help: helpContacts,
  venue: {address: guideVenue, best_way_in: bestWay, getting_there: venueGetting,
    walk_video_url: walkUrl, registration: venueRegistration,
    doors: fact('Doors'), arrive: fact('Arrive'), seated_by: seatedBy, programme_starts: fact('Programme starts'),
    source_ids: [venueSource]},
  source_ids: guideSourceIds};
Object.assign(events[0], {tagline, registration_status: 'fully_booked', registration_note: fullyBooked});
events[0].source_ids.push(guideSourceIds[0] , taglineSource);
const truly_yours = {tagline, title: trulyTitle, text: trulyText, source_ids: [taglineSource]};
// Agent-to-Agent (A2A) Talks (/agent-to-agent): AI-generated videos, kept apart
// from speakers, talks and sessions on purpose.
const a2aDataFile = 'src/data/agentToAgent.ts';
const a2aPageFile = 'src/pages/AgentToAgent.tsx';
read(a2aDataFile); read(a2aPageFile);
const a2aText = fs.readFileSync(path.join(root, a2aDataFile), 'utf8');
const a2aRows = [...a2aText.matchAll(/\{\s*session:\s*"(\d+)",\s*title:\s*"([^"]+)",\s*videoId:\s*"([^"]+)",\s*tag:\s*"([^"]+)"(?:,\s*durationSec:\s*(\d+))?/g)];
if (a2aRows.length !== (a2aText.match(/\bsession:\s*"/g) || []).length || !a2aRows.length)
  throw new Error('A2A talk data shape changed');
const a2aUrl = site + '/agent-to-agent';
const a2aDisclaimer = clean(only(jsxTexts(a2aPageFile, 'p'), t => t.startsWith('These videos are produced'), 'A2A disclaimer'));
const a2aIntro = clean(only(jsxTexts(a2aPageFile, 'p'), t => t.startsWith('A series of short'), 'A2A intro'));
const a2aTitle = clean(only(jsxTexts(a2aPageFile, 'span'), t => t.startsWith('Agent-to-Agent'), 'A2A title'));
const mmss = n => `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`;
const a2aVideos = a2aRows.map(([, session, title, videoId, tag, dur]) => ({
  id: 'a2a-' + session, session, title: clean(title), youtube_id: videoId,
  url: 'https://www.youtube.com/watch?v=' + videoId, tag,
  duration_sec: dur ? Number(dur) : null, duration: dur ? mmss(Number(dur)) : null}));
const a2aSource = source('a2a-talks', a2aUrl, [a2aTitle, a2aIntro, a2aDisclaimer,
  ...a2aVideos.map(v => `${v.session} ${v.title} (${v.tag})`)].join('\n'), null, 'a2a-talks');
const a2a_talks = {url: a2aUrl, title: a2aTitle, intro: a2aIntro, disclaimer: a2aDisclaimer,
  videos: a2aVideos, source_ids: [a2aSource]};
// Gallery (/gallery, /gallery/<slug>) and London recordings (/london-2026/videos),
// mirrored from src/data/talks.ts. talks.ts derives its rows from agenda,
// speakers, sf-code-engineering and the A2A data; we rebuild them from those
// literals (never executing site code) and fail if the mapping drifts.
const talksFile = 'src/data/talks.ts';
const talksText = read(talksFile);
const sfCodeFile = 'src/data/sf-code-engineering.ts';
read(sfCodeFile);
for (const needle of [
  'slug: `london-2026-${slugify(slot.title)}`.slice(0, 90).replace(/-$/, "")',
  'status: "recording-coming-soon"',
  'slug: `sf-code-engineering-${slugify(s.talk!.title)}`.slice(0, 90).replace(/-$/, "")',
  'topics: ["Code", "Harness"],',
  'slot.speakerSlug !== "meryem-arik"',
  'slug: "london-2026-lightning-talks"',
  'slug: "sf-code-engineering-2026-recap"',
  'const londonRecordingIds',
  'const londonRecordingOrder',
  'slug: `a2a-${v.session}-${slugify(v.title)}`',
  'aiGenerated: true',
  'export const londonVideos: Talk[] = [londonWelcome, ...londonTalks, londonLightningTalks];',
  'export const sfGallery: Talk[] = sfRecordings;',
  'export const talks: Talk[] = [...londonVideos, ...sfRecordings, ...a2aTalks];',
]) if (!talksText.includes(needle)) throw new Error('talks.ts drift: ' + needle);
// Meryem Arik asked that her talk not be published. Keep her recording out of
// the gallery and /london-2026/videos, even if a site commit lists it.
const korchaginNotice = 'Recording coming soon, awaiting approval.';
if (!talksText.includes('"' + korchaginNotice + '"')) throw new Error('talks.ts drift: Korchagin recording notice');
const londonBlock = talksText.slice(talksText.indexOf('const londonTalks'), talksText.indexOf('const londonWelcome'));
const sfCodeBlock = talksText.slice(talksText.indexOf('export const codeEngineeringTalks'), talksText.indexOf('const sfRecordings'));
if (/transcript/.test(londonBlock + sfCodeBlock)) throw new Error('talks.ts now publishes transcripts on London or Code Engineering talks; mirror them');
if (!/status: "recording-coming-soon"/.test(sfCodeBlock) || /status: "upcoming"|youtubeId/.test(sfCodeBlock)) {
  throw new Error('talks.ts drift: Code Engineering talks must stay recording-coming-soon without a YouTube id');
}
const galleryPagesText = read('src/pages/Gallery.tsx');
if (!galleryPagesText.includes('const all = [...londonVideos, ...sfGallery];')) throw new Error('Gallery page drift');
const londonVideosPage = site + '/london-2026/videos';
read('src/pages/LondonVideos.tsx');
const talkSlug = text => text.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const siteDisciplines = constant('disciplines').map(d => ({
  id: d.id, title: clean(d.title), short: d.short, description: clean(d.description),
  ...(d.principles ? {principles: clean(d.principles)} : {}),
  ...(d.origin && d.origin.label && d.origin.href ? {origin: {label: d.origin.label, href: d.origin.href}} : {}),
}));
// Frontier Engineering curated override (scripts/curated/frontier-engineering.json):
// site main does not yet list this discipline. Draft site PR #24 does. Drift guards
// keep the override honest and print a note once the site publishes the same entry.
const curatedFrontierText = fs.readFileSync(
  path.join(path.dirname(fileURLToPath(import.meta.url)), 'curated', 'frontier-engineering.json'),
  'utf8',
);
hash.update('scripts/curated/frontier-engineering.json').update(curatedFrontierText);
const curatedFrontier = JSON.parse(curatedFrontierText);
const frontierHint = 'Review scripts/curated/frontier-engineering.json and docs/SITE-SYNC.md (Frontier Engineering curated override).';
if (curatedFrontier.id !== 'frontier' || curatedFrontier.title !== 'Frontier Engineering') {
  throw new Error('Frontier Engineering override has the wrong id or title. ' + frontierHint);
}
const siteFrontier = siteDisciplines.find(d => d.id === curatedFrontier.id);
const frontierEntry = {
  id: curatedFrontier.id,
  title: curatedFrontier.title,
  short: curatedFrontier.short,
  description: clean(curatedFrontier.description),
  ...(curatedFrontier.principles ? {principles: clean(curatedFrontier.principles)} : {}),
  ...(curatedFrontier.origin && curatedFrontier.origin.label && curatedFrontier.origin.href
    ? {origin: {label: curatedFrontier.origin.label, href: curatedFrontier.origin.href}} : {}),
};
function sameFrontier(a, b) {
  return a.title === b.title && a.description === b.description
    && (a.principles || '') === (b.principles || '')
    && JSON.stringify(a.origin || null) === JSON.stringify(b.origin || null);
}
if (siteFrontier) {
  if (sameFrontier(siteFrontier, frontierEntry)) {
    console.log('NOTE Frontier Engineering: the site now publishes the same entry. The override is redundant; confirm and retire it.');
  } else {
    const diffs = ['title', 'description', 'principles', 'origin'].filter(k => JSON.stringify(siteFrontier[k] || null) !== JSON.stringify(frontierEntry[k] || null));
    console.log('NOTE Frontier Engineering: using the site entry, which differs from the curated override (' + diffs.join(', ') + '). ' + frontierHint);
  }
} else {
  const at = siteDisciplines.findIndex(d => d.id === 'decision');
  if (at >= 0) siteDisciplines.splice(at, 0, frontierEntry);
  else siteDisciplines.push(frontierEntry);
  console.log('NOTE Frontier Engineering: curated override added; the site does not yet list this discipline.');
}
// Verification Engineering curated discipline (scripts/curated/verification-engineering.json).
// The site does not list it yet. Drift guards keep the override honest and print a note
// once the site publishes the same entry so the override can be retired.
{
  const file = 'verification-engineering.json';
  const text = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), 'curated', file), 'utf8');
  hash.update('scripts/curated/' + file).update(text);
  const curated = JSON.parse(text);
  const hint = 'Review scripts/curated/' + file + ' and docs/VERIFY.md.';
  if (curated.id !== 'verification' || curated.title !== 'Verification Engineering') {
    throw new Error('Verification Engineering override has the wrong id or title. ' + hint);
  }
  const entry = {
    id: curated.id, title: curated.title, short: curated.short,
    description: clean(curated.description), principles: clean(curated.principles),
  };
  const onSite = siteDisciplines.find(d => d.id === entry.id);
  if (onSite) {
    if (!onSite.principles && entry.principles) onSite.principles = entry.principles;
    const diffs = ['title', 'description', 'principles'].filter(k => (onSite[k] || '') !== (entry[k] || ''));
    console.log(diffs.length
      ? 'NOTE Verification Engineering: using the site entry, which differs from the override (' + diffs.join(', ') + '). ' + hint
      : 'NOTE Verification Engineering: the site now publishes the same entry. The override is redundant; confirm and retire it.');
  } else {
    const at = siteDisciplines.findIndex(d => d.id === 'decision');
    if (at >= 0) siteDisciplines.splice(at, 0, entry); else siteDisciplines.push(entry);
    console.log('NOTE Verification Engineering: curated override added; the site does not yet list this discipline.');
  }
}
const shortFor = slug => siteDisciplines.filter(d => (speakerDisciplines[slug] || []).includes(d.id)).map(d => d.short);
const eventIdFor = id => id === 'london-2026' ? london : id;
const literalTalk = r => ({slug: r.slug, title: clean(r.title), kind: r.kind, city: r.city, event_id: eventIdFor(r.eventId),
  event_name: r.eventName, event_url: r.eventHref === '/san-francisco' ? sfEvents : site + r.eventHref, date: r.date || null, speaker: r.speaker ?? null, topics: r.topics,
  youtube_id: r.youtubeId ?? null, transcript: r.transcript ? clean(r.transcript) : null,
  summary: r.summary ? clean(r.summary) : null,
  recording_notice: r.recordingNotice || null,
  ai_generated: false, status: r.status, session_id: null});
const talks = [];
const welcome = constant('londonWelcome');
const lightning = constant('londonLightningTalks');
const recordingIds = constant('londonRecordingIds');
const recordingOrder = constant('londonRecordingOrder');
talks.push({...literalTalk(welcome), gallery: 'london'});
const londonTalkSlots = constant('agenda')
  .filter(a => a.kind === 'talk' && a.speakerSlug && a.speakerSlug !== 'meryem-arik')
  .sort((a, b) => recordingOrder.indexOf(a.speakerSlug) - recordingOrder.indexOf(b.speakerSlug));
if (recordingOrder.length !== londonTalkSlots.length ||
    recordingOrder.some(s => !londonTalkSlots.some(a => a.speakerSlug === s))) {
  throw new Error('talks.ts drift: londonRecordingOrder does not match the published London talks (Meryem Arik is excluded from /london-2026/videos)');
}
for (const slot of londonTalkSlots) {
  const sp = roster.find(r => r.slug === slot.speakerSlug);
  const slug = `london-2026-${talkSlug(slot.title)}`.slice(0, 90).replace(/-$/, '');
  const youtubeId = recordingIds[sp.slug] || null;
  const recordingNotice = sp.slug === 'alexander-korchagin' ? korchaginNotice : null;
  talks.push({slug, title: slot.title, kind: 'talk', city: 'London', event_id: london,
    event_name: 'Agent Engineering London 2026', event_url: site + '/london-2026', date: '2026-10-16',
    speaker: {name: sp.name, role: sp.role, company: sp.company, slug: sp.slug}, topics: shortFor(sp.slug),
    youtube_id: youtubeId, transcript: null, recording_notice: recordingNotice,
    ai_generated: false, status: youtubeId ? 'recorded' : 'recording-coming-soon', session_id: slot.id, gallery: 'london'});
}
talks.push({...literalTalk(lightning), gallery: 'london'});
for (const r of constant('sfRecordings')) talks.push({...literalTalk(r), gallery: 'san-francisco'});
for (const v of a2aVideos) {
  talks.push({slug: `a2a-${v.session}-${talkSlug(v.title)}`, title: v.title, kind: 'a2a', city: 'Online',
    event_id: null, event_name: 'Agent-to-Agent (A2A) Talks', event_url: a2aUrl, date: null, speaker: null,
    topics: [v.tag], youtube_id: v.youtube_id, transcript: null, ai_generated: true, status: 'recorded', session_id: null, gallery: 'a2a'});
}
// Code Engineering SF talks are listed on /san-francisco/events only: no gallery page.
const codeSpeakers = constant('codeEngineeringSpeakers');
for (const s of codeSpeakers) {
  const slug = `sf-code-engineering-${talkSlug(s.talk.title)}`.slice(0, 90).replace(/-$/, '');
  talks.push({slug, title: s.talk.title, kind: 'talk', city: 'San Francisco', event_id: 'sf-code-engineering-2026',
    event_name: 'Code Engineering San Francisco', event_url: sfEvents, date: '2026-10-27',
    speaker: {name: s.name, role: s.role, company: s.company, slug: s.slug}, topics: ['Code', 'Harness'],
    youtube_id: null, transcript: null, recording_notice: null, ai_generated: false, status: 'recording-coming-soon', session_id: null, gallery: null});
}
if (talks.some(t => t.speaker && t.speaker.slug === 'meryem-arik')) throw new Error('Meryem Arik recording must not be exported');
if (new Set(talks.map(t => t.slug)).size !== talks.length) throw new Error('Duplicate talk slugs');
for (const t of talks) {
  t.url = t.gallery ? site + '/gallery/' + t.slug : sfEvents;
  t.source_ids = [source('talk-' + t.slug, t.url, [t.title, t.speaker ? `${t.speaker.name}, ${t.speaker.role} at ${t.speaker.company}` : null,
    t.summary || null, t.recording_notice || null, t.event_name, t.ai_generated ? 'AI-generated video.' : null,
    t.youtube_id ? 'https://www.youtube.com/watch?v=' + t.youtube_id : null, t.status].filter(Boolean).join('\n'), t.event_id, t.kind === 'a2a' ? 'a2a-talks' : 'talk')];
}
source('london-videos', londonVideosPage, 'Agent Engineering London 2026 recordings. Playlist: ' +
  constant('LONDON_RECORDINGS_PLAYLIST') + '. ' +
  talks.filter(t => t.gallery === 'london').map(t => t.title + (t.youtube_id
    ? ' (https://www.youtube.com/watch?v=' + t.youtube_id + ')'
    : ' (' + (t.recording_notice || 'recording coming soon') + ')')).join('. ') + '.',
  london, 'recordings');
// SF Code Engineering roster: roles and links from sf-code-engineering.ts.
for (const s of codeSpeakers) {
  const sp = speakers.find(p => p.id === s.slug && p.event_ids.includes('sf-code-engineering-2026'));
  if (!sp || sp.name !== s.name || sp.talk_title !== s.talk.title) throw new Error('SF Code Engineering roster drift: ' + s.slug);
  Object.assign(sp, {role: s.role, company: s.company, company_url: s.companyUrl || null,
    links: s.links ? Object.fromEntries(Object.entries(s.links).filter(([, v]) => v)) : null});
}
// Next and previous editions from src/data/events.ts.
const conferencesData = constant('conferences');
const nextConf = conferencesData.find(c => c.status === 'announced' || c.status === 'upcoming');
const prevConf = conferencesData.find(c => c.status === 'past');
const site_links = {next_event: nextConf ? {name: nextConf.name, when: nextConf.when, url: nextConf.id === 'london-2027' ? site + '/' : site + nextConf.href} : null,
  previous_event: prevConf ? {name: prevConf.name, when: prevConf.when, url: site + prevConf.href} : null,
  london_2027: site + '/', san_francisco_2027: site + '/san-francisco',
  london_2026: site + '/london-2026', gallery: site + '/gallery', london_videos: londonVideosPage, agenteng: site + '/agenteng'};

// Upcoming 2027 conferences: London 2027 Builders Edition and San Francisco 2027.
// London 2027 is a curated override layered on the site export (scripts/curated/london-2027.json).
// The site now publishes Crowne Plaza London Docklands and 24 February 2027. expect_site.venue_name
// still records the historical Everyman name. The drift guards below fail when the site changes in a
// way the override does not expect, and print a note once the site publishes the same facts so the
// override can be retired.
const london2027Data = constant('london2027');
const london2027Id = 'agenteng-london-2027';
const london2027Url = site + '/';  // the site serves London 2027 on its homepage; /london-2027 redirects there
const curatedText = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), 'curated', 'london-2027.json'), 'utf8');
hash.update('scripts/curated/london-2027.json').update(curatedText);
const curated = JSON.parse(curatedText);
const overrideHint = 'Review scripts/curated/london-2027.json and docs/SITE-SYNC.md (London 2027 curated override).';
if (curated.id !== london2027Id) throw new Error('London 2027 override has the wrong event id');
if (london2027Data.date !== curated.expect_site.date || curated.date !== curated.expect_site.date) {
  throw new Error(`London 2027 date drift: site publishes ${london2027Data.date}, override expects ${curated.expect_site.date}. ${overrideHint}`);
}
if (`${london2027Data.name}: ${london2027Data.edition}` !== curated.title) {
  throw new Error(`London 2027 title drift: site publishes "${london2027Data.name}: ${london2027Data.edition}". ${overrideHint}`);
}
if (curated.expect_site.page !== london2027Url) throw new Error('London 2027 page drift in override');
// Curated ticket windows must match the site when the site publishes them (newer site commits do).
{
  const siteTickets = london2027Data.registration && london2027Data.registration.tickets;
  const prices = curated.offers.map(o => o.amount);
  if (curated.registration_status !== 'open' || !/^https:\/\/luma\.com\//.test(curated.registration_url || '') || curated.offers.length !== 3) {
    throw new Error('London 2027 override must be open with a Luma registration_url and three offers. ' + overrideHint);
  }
  if (siteTickets) {
    const sitePrices = [siteTickets.earlyBird.price, siteTickets.regular.price, siteTickets.lateBird.price];
    if (JSON.stringify(prices) !== JSON.stringify(sitePrices)) {
      throw new Error(`London 2027 ticket price drift: site publishes ${sitePrices.join('/')}, override has ${prices.join('/')}. ${overrideHint}`);
    }
    if (london2027Data.registration.url && london2027Data.registration.url !== curated.registration_url) {
      throw new Error('London 2027 registration URL drift. ' + overrideHint);
    }
  }
}
const siteVenueName = london2027Data.venue.name;
if (siteVenueName === curated.venue_details.name) {
  console.log('NOTE London 2027: the site now publishes the curated venue. The venue override is redundant; confirm and retire it.');
} else if (siteVenueName === curated.expect_site.venue_name) {
  console.log(`NOTE London 2027: curated venue ${curated.venue_details.name} overrides the site venue ${siteVenueName}.`);
} else {
  throw new Error(`London 2027 venue drift: site publishes "${siteVenueName}", which is neither the stale venue "${curated.expect_site.venue_name}" nor the curated "${curated.venue_details.name}". ${overrideHint}`);
}
const siteSpeakers = constant('london2027ConfirmedSpeakers');
for (const s of siteSpeakers) {
  const match = curated.speakers.find(c => c.name === s.name);
  if (!match) throw new Error(`London 2027 speaker drift: the site lists ${s.name}, who is not in the curated override. ${overrideHint}`);
  if (match.company !== s.company || (match.role && s.role && match.role !== s.role)) {
    throw new Error(`London 2027 speaker drift for ${s.name}: site ${s.role} at ${s.company}, override ${match.role} at ${match.company}. ${overrideHint}`);
  }
}
if (siteSpeakers.length === curated.speakers.length && siteSpeakers.length > 0) {
  console.log('NOTE London 2027: the site lists the same speakers as the override. The speaker override is redundant; confirm and retire it.');
} else {
  console.log(`NOTE London 2027: curated override supplies ${curated.speakers.length} confirmed speakers; the site lists ${siteSpeakers.length}.`);
}
const siteFaqs = constant('london2027Faqs');
console.log(`NOTE London 2027: ${siteFaqs.length} site FAQs are replaced by ${curated.faqs.length} curated FAQs (the site FAQs still carry the stale venue, talk counts and sponsor text).`);
const london2027Src = source(london2027Id, london2027Url, curated.source_text, london2027Id, 'event');
events.push({
  id: london2027Id,
  title: curated.title,
  city: london2027Data.city,
  timezone: 'Europe/London',
  date: curated.date,
  date_precision: 'day',
  venue: curated.venue,
  venue_details: curated.venue_details,
  page_url: london2027Url,
  track: 'single',
  start: curated.start,
  end: curated.end,
  speaker_submission_status: 'invited_only',
  tagline: curated.tagline,
  format_note: curated.format_note,
  programme_note: curated.programme_note,
  talks_announced: curated.talks_announced,
  registration_status: curated.registration_status,
  registration_note: curated.registration_note,
  registration_url: curated.registration_url,
  offers: curated.offers,
  source_ids: [london2027Src],
});
for (const c of curated.speakers) {
  const sid = source(
    'london2027-speaker-' + c.id,
    london2027Url + 'london-2027/speakers#speaker-' + c.id,
    `${c.name}, ${[c.role, c.company].filter(Boolean).join(', ')}. Confirmed speaker for ${curated.title}. Talk topic and title: announcing soon.`,
    london2027Id,
    'speaker',
  );
  // Keep the public profiles intact across every protocol and discovery view.
  const details = Object.fromEntries(
    ['company_url', 'location', 'links', 'projects', 'disciplines', 'announced_on']
      .filter(key => c[key] !== undefined).map(key => [key, c[key]])
  );
  const existing = speakers.find(s => s.id === c.id);
  if (existing) {
    if (existing.name !== c.name || existing.company !== c.company || (c.role && existing.role !== c.role)) {
      throw new Error(`London 2027 speaker ${c.id} differs from the existing speaker record (${existing.role} at ${existing.company}). ${overrideHint}`);
    }
    Object.assign(existing, details);
    existing.event_ids.push(london2027Id);
    existing.source_ids.push(sid);
  } else {
    speakers.push({id: c.id, name: c.name, role: c.role, company: c.company, ...details, event_ids: [london2027Id], source_ids: [sid]});
  }
}
for (const [i, f] of curated.faqs.entries()) {
  const sid = source('london2027-faq-' + i, london2027Url + '#faq', f.question + '\n' + f.answer, london2027Id, 'faq');
  faqs.push({id: 'london2027-faq-' + i, question: clean(f.question), answer: clean(f.answer), event_id: london2027Id, source_ids: [sid]});
}

const sf2027Conf = conferencesData.find(c => c.id === 'san-francisco-2027');
if (!sf2027Conf || !sf2027Conf.startDate) throw new Error('San Francisco 2027 conference drift in events.ts');
const sf2027Id = 'agenteng-sf-2027';
const sf2027Url = site + '/san-francisco';
const sf2027Src = source(
  sf2027Id,
  sf2027Url,
  `${sf2027Conf.name} 2027. ${sf2027Conf.when}. San Francisco, venue to be announced. Builder-led technical AI agent conference covering all 14 agent engineering disciplines. Speakers and venue announcing soon.`,
  sf2027Id,
  'event',
);
events.push({
  id: sf2027Id,
  title: `${sf2027Conf.name} 2027`,
  city: 'San Francisco',
  timezone: 'America/Los_Angeles',
  date: sf2027Conf.startDate,
  // Site main 2ab36f6 made SF 2027 month-only ("2027-06", "June 2027 (date TBC)").
  date_precision: /^\d{4}-\d{2}$/.test(sf2027Conf.startDate) ? 'month' : 'day',
  venue: 'San Francisco, venue to be announced',
  page_url: sf2027Url,
  track: 'single',
  speaker_submission_status: 'invited_only',
  tagline: 'There are many Agent conferences. This one is truly yours.',
  registration_status: 'coming_soon',
  registration_note: 'Speakers and venue announcing soon.',
  source_ids: [sf2027Src],
});
for (const [i, f] of constant('sfFaqs').entries()) {
  const sid = source('sf2027-faq-' + i, sf2027Url + '#faq', f.question + '\n' + f.answer, sf2027Id, 'faq');
  faqs.push({id: 'sf2027-faq-' + i, question: clean(f.question), answer: clean(f.answer), event_id: sf2027Id, source_ids: [sid]});
}
for (const e of events) e.page_url = e.page_url || (e.id === london ? site + '/london-2026' : e.city === 'San Francisco' ? sfEvents : site + '/london');
const source_hash=hash.digest('hex');
const catalogue={schema_version:1,version:'website-'+source_hash.slice(0,12),published_at:new Date().toISOString(),
  source_commit:execFileSync('git',['-C',root,'rev-parse','HEAD'],{encoding:'utf8'}).trim(),source_hash,
  events,speakers,sessions,faqs,sponsors,support_options,themes,hq:hq_content,about:{...about,truly_yours},guide,a2a_talks,talks,disciplines:siteDisciplines,site_links,sources};
fs.mkdirSync(path.dirname(output),{recursive:true});
fs.writeFileSync(output,JSON.stringify(catalogue,null,2)+'\n');
console.log(`Exported ${events.length} events, ${speakers.length} speakers, ${sessions.length} sessions, ${faqs.length} faqs, ${guide.sections.length} guide sections, ${a2aVideos.length} A2A talks, ${talks.filter(t => t.gallery).length} gallery items, ${talks.length} talks to ${output}`);
