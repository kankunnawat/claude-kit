#!/usr/bin/env node
// lint.mjs — check a spec page against the page contract in SKILL.md before delivery.
//   node lint.mjs <page.html> [--md <spec.md>] [--root <repo>] [--quiet] [--all]
// A page whose basename date is before CONTRACT_SINCE predates this contract and is skipped; --all lints it anyway.
// Errors break the contract (wrong shape, transcribed .md, missing parts, hex colors in SVG,
// a cited path that does not exist under --root). Warnings are word budgets and plain-words
// checks. Exit 1 on errors. No dependencies.
//
// The STE word list, the contraction, perfect-tense and passive-voice checks are adapted from
// pack.mjs in Thariq Shihipar's html-plan plugin (github.com/anthropics/claude-plugins-community,
// html-plan, MIT per its plugin.json; the repository is Apache-2.0).
import { readFileSync, existsSync, statSync } from 'node:fs';
import { resolve, basename, relative } from 'node:path';

const argv = process.argv.slice(2);
const opt = (n) => { const i = argv.indexOf(n); return i >= 0 ? argv[i + 1] : undefined; };
const input = argv.find((a, i) => !a.startsWith('-') && !['--md', '--root'].includes(argv[i - 1]));
if (!input) { console.error('usage: node lint.mjs <page.html> [--md <spec.md>] [--root <repo>] [--quiet] [--all]'); process.exit(2); }
const quiet = argv.includes('--quiet');
const pagePath = resolve(input);
const CONTRACT_SINCE = '2026-09-25'; // card + review page + decide card, claude-kit cc161c9
const pageDate = basename(pagePath).match(/^(\d{4}-\d{2}-\d{2})/)?.[1];
if (pageDate && pageDate < CONTRACT_SINCE && !argv.includes('--all')) { console.log(`– skipped: ${relative(process.cwd(), pagePath) || pagePath} predates the page contract (${CONTRACT_SINCE}); pass --all to lint it`); process.exit(0); }
const mdPath = resolve(opt('--md') || pagePath.replace(/\.html?$/, '.md'));
const root = opt('--root') ? resolve(opt('--root').replace(/^~(?=\/)/, process.env.HOME)) : null;

const html = readFileSync(pagePath, 'utf8');
const errors = [], warns = [];
const err = (m) => errors.push(m), warn = (m) => warns.push(m);

/* ── a small HTML tree: enough to count children and read text ── */
const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr', 'path', 'rect', 'circle', 'line', 'use', 'polyline', 'polygon', 'ellipse']);
const RAW = new Set(['script', 'style']);
const attrsOf = (s) => { const o = {}; s.replace(/([\w:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g, (_, k, a, b, c) => { o[k.toLowerCase()] = a ?? b ?? c ?? ''; return ''; }); return o; };
function parse(src) {
  const root = { tag: '#root', attrs: {}, kids: [], parent: null };
  let cur = root; const re = /<!--[\s\S]*?-->|<!doctype[^>]*>|<\/([a-zA-Z][\w:-]*)\s*>|<([a-zA-Z][\w:-]*)([^>]*?)(\/?)>|([^<]+)/gi; let m;
  while ((m = re.exec(src))) {
    if (m[0].startsWith('<!')) continue;
    if (m[1]) { const t = m[1].toLowerCase(); let n = cur; while (n && n.tag !== t) n = n.parent; if (n && n.parent) cur = n.parent; continue; }
    if (m[2]) {
      const tag = m[2].toLowerCase(); const node = { tag, attrs: attrsOf(m[3]), kids: [], parent: cur, line: src.slice(0, m.index).split('\n').length }; cur.kids.push(node);
      if (RAW.has(tag)) { const close = src.indexOf(`</${tag}`, re.lastIndex); node.kids.push({ tag: '#text', text: src.slice(re.lastIndex, close < 0 ? src.length : close), parent: node }); re.lastIndex = close < 0 ? src.length : close; continue; }
      if (!m[4] && !VOID.has(tag)) cur = node; continue;
    }
    if (m[5] && m[5].trim()) cur.kids.push({ tag: '#text', text: m[5], parent: cur });
  }
  return root;
}
const cls = (n) => (n.attrs?.class || '').split(/\s+/).filter(Boolean);
const has = (n, c) => cls(n).includes(c);
const els = (n) => n.kids.filter((k) => k.tag !== '#text');
const all = (n, pred, out = []) => { for (const k of n.kids) { if (k.tag !== '#text') { if (pred(k)) out.push(k); all(k, pred, out); } } return out; };
const unent = (s) => s.replace(/&minus;/g, '−').replace(/&rarr;/g, '→').replace(/&middot;/g, '·').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&#x27;/g, "'");
const BLOCK = new Set(['p', 'li', 'div', 'h1', 'h2', 'h3', 'h4', 'section', 'article', 'header', 'footer', 'td', 'th', 'dt', 'dd', 'small', 'b']);
const text = (n, skip = new Set(['script', 'style', 'svg'])) => n.tag === '#text' ? unent(n.text) : skip.has(n.tag) ? '' : n.kids.map((k) => text(k, skip)).join('') + (BLOCK.has(n.tag) ? '\n' : '');
const norm = (s) => unent(s).replace(/<[^>]+>/g, ' ').toLowerCase().replace(/[`*_"'“”‘’:()\[\]]/g, ' ').replace(/[^a-z0-9→+−~=\s-]/g, ' ').replace(/\s+/g, ' ').trim();
const wc = (s) => s.trim().split(/\s+/).filter(Boolean).length;

const doc = parse(html);
const byTag = (t) => all(doc, (n) => n.tag === t);
const byClass = (c) => all(doc, (n) => has(n, c));

/* ── header, reply bar, footer ── */
const h1 = byTag('h1')[0];
const h1Text = h1 ? text(h1).replace(/\s+/g, ' ').trim() : '';
if (!h1) err('no <h1>');
else if (!/^(Approve|Approved|Review):\s+\S/.test(h1Text)) err(`h1 must start with "Approve:" or "Review:" ("Approved:" once the user has approved) — got "${h1Text.slice(0, 60)}"`);
else if (wc(h1Text) > 14) warn(`h1 is ${wc(h1Text)} words — one plain sentence`);
if (!byClass('lede').length) warn('no .lede sentence under the h1');

const reply = byClass('reply')[0];
const decide = byClass('decide')[0];
if (!decide) { err('no .decide card — "For you to decide" with the reply bar, even when no question is open'); if (reply) err('a .reply bar outside a .decide card'); }
else {
  if (!reply) err('the decide card has no .reply bar');
  else { const t = text(reply).replace(/\s+/g, ' ').trim(); if (!/^Reply "approved"/.test(t)) warn(`.reply does not carry the contract sentence (Reply "approved" …) — got "${t.slice(0, 70)}"`); }
  const dt = text(decide);
  const tracker = dt.match(/\b(In Progress|Unassigned|Backlog|To Do|Todo|Done|Blocked|In Review|Sprint \d+)\b/g);
  if (tracker) err(`tracker status in the decide card: ${[...new Set(tracker)].join(', ')} — it holds spec decisions and questions only`);
  for (const li of all(decide, (n) => n.tag === 'li' && n.parent && has(n.parent, 'qs'))) { const t = text(li); if (!/I recommend/i.test(t)) warn(`decide question without "I recommend …": "${t.replace(/\s+/g, ' ').trim().slice(0, 60)}"`); }
}

const foot = byClass('foot')[0];
if (!foot) err('no .foot line with the .md path');
else { const ft = text(foot); const mdName = basename(mdPath); if (!ft.includes(mdName)) err(`.foot does not name the .md (${mdName}) — got "${ft.replace(/\s+/g, ' ').trim().slice(0, 80)}"`); }

/* ── kind: card or review page ── */
const panels = byClass('panels')[0];
const chg = byClass('chg');
const kind = panels ? 'review' : chg.length ? 'card' : null;
if (!kind) err('neither a .panels section (review page) nor .chg lines (card) — start from card.html or review.html');

if (kind === 'card') {
  const add = chg.filter((n) => has(n, 'add')).length, del = chg.filter((n) => has(n, 'del')).length, same = chg.filter((n) => has(n, 'same')).length;
  if (!add && !del) err('card: no + or − line in "What changes"');
  if (!same) warn('card: no = line — say what stays exactly as it is');
  if (!byClass('risk-row').length) err('card: no "Risk → answer" rows');
  if (byTag('svg').length || byClass('mini').length) warn('card: carries pictures — a card is text only; a change that needs a picture is a review page');
}
if (kind === 'review') {
  const ps = els(panels).filter((n) => has(n, 'panel'));
  if (ps.length !== 4) err(`review: ${ps.length} panels — exactly four (today, fix, flow, reach)`);
  const want = ['today', 'fix', 'flow', 'reach'];
  want.forEach((c, i) => { if (ps[i] && !has(ps[i], c)) err(`review: panel ${i + 1} is not .${c}`); });
  for (const c of ['today', 'fix']) {
    const p = ps.find((n) => has(n, c)); if (!p) continue;
    const kids = els(p); const sig = kids.map((k) => has(k, 'kicker') ? 'kicker' : k.tag === 'h2' ? 'h2' : has(k, 'pic') ? 'pic' : has(k, 'words') ? 'words' : k.tag).join(',');
    if (sig !== 'kicker,h2,pic,words') err(`review: .${c} holds [${sig}] — exactly kicker, h2, .pic, .words so panels 1 and 2 line up`);
    const pic = kids.find((k) => has(k, 'pic')); if (pic && !all(pic, (n) => n.tag === 'svg' || has(n, 'mini')).length) err(`review: .${c} .pic has no svg and no .mini screen`);
  }
  const flow = ps.find((n) => has(n, 'flow')); if (flow && !all(flow, (n) => has(n, 'steps') || n.tag === 'svg').length) err('review: panel 3 has neither ol.steps nor a swimlane svg');
  const reach = ps.find((n) => has(n, 'reach')); if (reach) { const map = all(reach, (n) => has(n, 'map'))[0]; if (!map) err('review: panel 4 has no .map'); else if (!all(map, (n) => has(n, 'blk')).length) err('review: panel 4 .map has no .blk blocks'); }
  if (!byClass('risk-row').length) err('review: no "Risk → answer" rows');
  // pictures: panels 1 and 2 should draw the same scene
  const t = ps.find((n) => has(n, 'today')), f = ps.find((n) => has(n, 'fix'));
  if (t && f) { const a = all(t, (n) => n.tag === 'svg').length + all(t, (n) => has(n, 'mini')).length, b = all(f, (n) => n.tag === 'svg').length + all(f, (n) => has(n, 'mini')).length; if (a && b && a !== b) warn(`review: panel 1 draws ${a} picture(s), panel 2 draws ${b} — copy panel 1 into panel 2, then change only what changes`); }
}

/* ── copy guard: the page carries the decision, the .md carries the depth ── */
const h2s = byTag('h2').map((n) => norm(text(n))).filter(Boolean);
const allowedH2 = kind === 'card' ? 3 : 6;
if (kind && h2s.length > allowedH2) err(`${h2s.length} h2 headings — a ${kind} has at most ${allowedH2}; extra sections mean the .md was transcribed`);
let md = null;
if (existsSync(mdPath)) {
  md = readFileSync(mdPath, 'utf8');
  const mdHeads = [...md.matchAll(/^#{2,3}\s+(.+)$/gm)].map((m) => norm(m[1])).filter(Boolean);
  const matched = h2s.filter((h) => mdHeads.some((m) => m === h || (h.length > 8 && (m.includes(h) || h.includes(m)))));
  if (matched.length >= 3 || (h2s.length && matched.length / h2s.length >= 0.5 && matched.length >= 2)) err(`${matched.length} of ${h2s.length} h2 headings repeat .md headings (${matched.slice(0, 3).map((x) => `"${x}"`).join(', ')}) — the page is not a mirror of the .md`);
  const body = text(doc, new Set(['script', 'style', 'svg', 'code']));
  const bodyWords = wc(body), mdWords = wc(md.replace(/```[\s\S]*?```/g, ' '));
  if (mdWords > 300 && bodyWords > 0.6 * mdWords) warn(`page prose is ${bodyWords} words vs ${mdWords} in the .md — the page should fit a screen or two`);
  for (const [sec, label] of [['Not yet specified', 'Left for later'], ['Out of scope', 'Not in this change']]) {
    const inMd = new RegExp(`^##\\s+${sec}`, 'm').test(md);
    const hasLabel = new RegExp(`${label}:`, 'i').test(body), hasMdLabel = new RegExp(`${sec}:`, 'i').test(body);
    if (inMd && !hasLabel && !hasMdLabel) err(`.md has "${sec}" but the page has no "${label}:" line`);
    else if (inMd && !hasLabel) warn(`the page says "${sec}:" — the contract label is "${label}:"`);
    if (!inMd) warn(`.md has no "## ${sec}" section (SKILL.md rule 2)`);
  }
} else warn(`no .md beside the page (${relative(process.cwd(), mdPath)}) — pass --md to run the copy guard`);

/* ── self-contained, no hex in svg ── */
for (const m of html.matchAll(/<(link|script|img|iframe)\b[^>]*\b(href|src)=["']?(https?:)?\/\/[^"'\s>]+/gi)) err(`line ${html.slice(0, m.index).split('\n').length}: external <${m[1]}> — the page is self-contained`);
if (/@import\s+url\(|url\(\s*["']?https?:/i.test(html)) err('stylesheet loads an external asset — inline everything');
if (/<img\b/i.test(html)) warn('<img> on the page — pictures are inline SVG and CSS, no screenshots');
for (const m of html.matchAll(/<svg\b[\s\S]*?<\/svg>/gi)) {
  const line = html.slice(0, m.index).split('\n').length;
  const hex = m[0].match(/\b(fill|stroke)\s*=\s*["']#[0-9a-fA-F]{3,8}["']|(fill|stroke)\s*:\s*#[0-9a-fA-F]{3,8}/g);
  if (hex) err(`svg at line ${line}: hardcoded ${[...new Set(hex.map((h) => h.replace(/\s+/g, '')))].slice(0, 3).join(', ')} — color only through the template's svg classes, so dark mode stays readable`);
}
if (/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/u.test(text(doc))) warn('emoji in the page text — the contract uses none');

/* ── cited paths: real over drawn ── */
// a segment is a plain name, a Next.js route group "(auth)" or a dynamic segment "[id]"
const PATH_RE = /(?:^|[\s(])((?:(?:[\w.@-]+|\([\w.-]+\)|\[[\w.-]+\])\/)+[\w.@-]+\.(?:[cm]?[jt]sx?|sql|py|rb|go|rs|swift|kt|java|css|scss|html|md|json|ya?ml|toml|sh|mjs|cjs|prisma|graphql|proto))(?::(\d+))?(?=$|[\s),.;])/g;
const citeHosts = [...byClass('blk'), ...chg.map((n) => els(n).pop() || n), ...all(doc, (n) => has(n, 'words') || has(n, 'risk-row'))];
const cites = new Map();
for (const host of citeHosts) for (const c of all(host, (n) => n.tag === 'code')) for (const m of text(c).matchAll(PATH_RE)) cites.set(`${m[1]}${m[2] ? ':' + m[2] : ''}`, { file: m[1], line: m[2] ? +m[2] : null });
if (root) {
  if (!cites.size && kind === 'review') warn('no path:line cited in panel 4 or the words — cite real files in small <code> where they exist');
  for (const [key, c] of cites) {
    const f = resolve(root, c.file);
    if (!f.startsWith(root)) { err(`cited path "${key}" escapes --root`); continue; }
    if (!existsSync(f) || !statSync(f).isFile()) { if (/\.(new|sketch)\b/.test(key)) continue; err(`cited path not found under --root: ${key}`); continue; }
    if (c.line) { const n = readFileSync(f, 'utf8').split('\n').length; if (c.line > n) err(`${key}: file has ${n} lines`); }
  }
} else if (cites.size) warn(`${cites.size} cited path(s) not checked — pass --root <repo> to check they exist`);

/* ── words: plain, short, STE ── */
{
  const prose = text(doc, new Set(['script', 'style', 'svg', 'code', 'title']));
  const low = prose.toLowerCase();
  const STE = { utilize: 'use', utilizes: 'uses', leverage: 'use', leverages: 'uses', facilitate: 'help', facilitates: 'helps', 'in order to': 'to', subsequently: 'then', aforementioned: 'this', 'prior to': 'before', additionally: 'also', furthermore: 'also', however: 'but', comprehensive: 'full', robust: 'strong', seamless: 'smooth', seamlessly: 'smoothly', numerous: 'many', commence: 'start', commences: 'starts', terminate: 'stop', terminates: 'stops', demonstrate: 'show', demonstrates: 'shows', indicate: 'show', indicates: 'shows', ensure: 'make sure', ensures: 'makes sure', perform: 'do', performs: 'does', 'carry out': 'do', 'carries out': 'does', obtain: 'get', obtains: 'gets', 'with respect to': 'about', 'due to the fact that': 'because', 'implement a solution': 'fix', 'is able to': 'can', 'in the event that': 'if' };
  const hits = Object.keys(STE).filter((w) => new RegExp(`\\b${w}\\b`).test(low));
  if (hits.length) warn(`plain words: ${hits.slice(0, 8).map((w) => `"${w}" → "${STE[w]}"`).join(', ')}${hits.length > 8 ? ` … ${hits.length - 8} more` : ''}`);
  const contr = [...new Set(low.match(/\b(?:\w+n['’]t|(?:it|that|there|here|what|let|who)['’]s|\w+['’](?:re|ve|ll))\b/g) || [])];
  if (contr.length) warn(`contractions: ${contr.slice(0, 6).join(', ')}`);
  const perfect = [...new Set(low.match(/\b(?:has|have|had) (?:been|already|not|never|just) \w+|\b(?:has|have|had) \w+ed\b/g) || [])];
  if (perfect.length) warn(`simple tenses, not "has/have + verb": ${perfect.slice(0, 4).map((x) => `"${x}"`).join(', ')}`);
  const passive = [...new Set(low.match(/\b(?:is|are|was|were|be|been|being) (?:\w+ed|written|sent|made|done|shown|taken|given|kept|held|read|run|set|put|built|chosen) by\b/g) || [])];
  if (passive.length) warn(`active voice: ${passive.slice(0, 4).map((x) => `"${x}"`).join(', ')}`);
  let long = 0; for (const s of prose.split(/(?<=[.!?])\s+|\n+/)) if (wc(s) > 28) long++;
  if (long) warn(`${long} sentence(s) over 28 words — one idea per sentence`);
}

/* ── report ── */
const rel = relative(process.cwd(), pagePath) || pagePath;
if (!quiet) { console.log(`\n${rel}${kind ? ` · ${kind}` : ''}${md ? '' : ' · no .md'}`); warns.forEach((m) => console.log('  ⚠ ' + m)); errors.forEach((m) => console.log('  ✗ ' + m)); }
if (errors.length) { console.log(`✗ ${errors.length} error(s), ${warns.length} warning(s) — ${rel}`); process.exit(1); }
console.log(`✓ lint clean${warns.length ? ` (${warns.length} warning(s))` : ''} — ${rel}`);
