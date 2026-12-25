// Guards the lesson: "Headless Chrome cannot produce a 390px capture on macOS."
// Also: "For a landing page the browser harness is the test suite." Read the evidence, not the verdict.
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { execSync } from 'node:child_process';

const usage = `Usage:
  verify.mjs --url http://127.0.0.1:4403 --out evidence/ [options]

  --viewports 1440x900,390x844   viewports to check (default 1440x900,390x844)
  --header <css selector>        header element; checks it stays pinned or hides deliberately
  --anchor <id>                  in-page anchor id, without the '#'
  --outbound <host>              every link to this host must carry utm_source
  --article </path/>             second page to load for console errors
  --phrase <text>                the page's search phrase; asserts it sits in title, h1, meta description, first paragraph, one h2
  --absolutes <w1,w2,...>        words the context forbids as stand-ins for measurements; counted, warning only

Writes checks.json and screenshots to --out. Exits 1 if any check fails.
reducedMotion sees CSS and Web Animations only; a requestAnimationFrame loop needs a site-specific check.
Playwright: a local install is used when present, else the global one (npm root -g); Chrome must be installed.`;

const argv = process.argv.slice(2);
if (argv.length === 0 || argv.includes('--help')) { console.log(usage); process.exit(argv.length === 0 ? 1 : 0); }
const flag = name => { const i = argv.indexOf(name); return i === -1 ? null : argv[i + 1]; };
const url = flag('--url');
const out = flag('--out');
if (!url || !out) { console.error('--url and --out are required'); process.exit(1); }
const viewports = (flag('--viewports') ?? '1440x900,390x844').split(',').map(v => {
  const [width, height] = v.split('x').map(Number);
  return { width, height };
});
const headerSelector = flag('--header');
const anchor = flag('--anchor');
const outbound = flag('--outbound');
const article = flag('--article');
const phrase = flag('--phrase');
const absolutes = (flag('--absolutes') ?? '').split(',').filter(Boolean);
mkdirSync(out, { recursive: true });

const localRequire = createRequire(resolve(process.cwd(), 'package.json'));
const { chromium } = (() => {
  try { return localRequire('playwright'); } catch {}
  const globalRoot = execSync('npm root -g', { encoding: 'utf8' }).trim();
  return createRequire(resolve(globalRoot, '@playwright/test/package.json'))('playwright');
})();

const pause = page => page.waitForTimeout(650);
const settle = async page => { await page.evaluate(() => document.fonts.ready).catch(() => {}); await pause(page); };
// A slow page can still be mid-scroll after a fixed pause. Count rendered frames, so a stalled page never looks still.
// Resolves false when the position (and the target's, for an inner scroller) keeps changing until the timeout.
const scrollStopped = (page, targetId = null) => page.evaluate(id => new Promise(done => {
  const read = () => `${scrollX},${scrollY},${document.getElementById(id)?.getBoundingClientRect().top}`;
  let last = read(), since = performance.now(), frames = 0;
  setTimeout(() => done(false), 15000);
  requestAnimationFrame(function check() {
    const now = read();
    if (now === last) frames += 1;
    else { last = now; since = performance.now(); frames = 0; }
    if (frames >= 10 && performance.now() - since >= 500) done(true);
    else requestAnimationFrame(check);
  });
}), targetId);
const scroll = async (page, y) => { await page.evaluate(y => scrollTo(0, y), y); await pause(page); return scrollStopped(page); };
const overflow = page => page.evaluate(() => ({ scrollWidth: document.scrollingElement.scrollWidth, innerWidth, scrollY }));
const box = async (page, selector) => {
  const el = page.locator(selector).first();
  if (await el.count() === 0) return { missing: selector, top: NaN, bottom: NaN, height: NaN, position: 'none' };
  return el.evaluate(el => {
    const r = el.getBoundingClientRect();
    return { top: r.top, bottom: r.bottom, height: r.height, position: getComputedStyle(el).position };
  });
};
// Each run keeps its own evidence, so the report follows the order of the runs, not which one finished first.
// Each also has its own browser: Chrome requests a missing favicon once, and a run that ignores console errors could take it.
const newRun = (label, check) => {
  const checks = {};
  const shots = [];
  const record = (name, pass, value) => { checks[name] = { pass: Boolean(pass), value }; };
  const shoot = async (page, name, fullPage = false) => {
    shots.push({ path: resolve(out, name), image: await page.screenshot({ fullPage }) });
  };
  const start = async () => {
    const browser = await chromium.launch({ channel: 'chrome' });
    try { await check({ browser, record, shoot }); } finally { await browser.close(); }
  };
  return { label, checks, shots, start };
};

const first = viewports[0];
const runs = [
  ...viewports.map(({ width, height }) => newRun(`${width}x${height}`, async ({ browser, record, shoot }) => {
    const tag = String(width);
    const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2 });
    const page = await context.newPage();
    const errors = [];
    let route = '/';
    page.on('console', msg => { if (msg.type() === 'error') errors.push({ route, type: 'console', text: msg.text() }); });
    page.on('pageerror', error => errors.push({ route, type: 'pageerror', text: error.message }));

    await page.goto(url);
    await settle(page);
    const overflowTop = await overflow(page);
    await shoot(page, `top-${tag}.png`);

    if (phrase && width === viewports[0].width) {
      const placement = await page.evaluate(p => {
        const has = s => (s ?? '').toLowerCase().includes(p.toLowerCase());
        const main = document.querySelector('main') ?? document.body;
        return {
          title: has(document.title),
          h1: has(document.querySelector('h1')?.innerText),
          description: has(document.querySelector('meta[name="description"]')?.content),
          firstParagraph: has(main.querySelector('p')?.innerText),
          h2: [...document.querySelectorAll('h2')].some(h => has(h.innerText)),
        };
      }, phrase);
      record('phrasePlacement', Object.values(placement).every(Boolean), { phrase, ...placement });
    }
    if (absolutes.length && width === viewports[0].width) {
      const counts = await page.evaluate(words => {
        const text = document.body.innerText;
        return Object.fromEntries(words.map(w => [w, text.split(w).length - 1]));
      }, absolutes);
      record('absoluteWords', true, { ...counts, note: 'warning only; a person judges each occurrence against the copy bar' });
    }

    // Tab first: setting the hash or scrolling moves the sequential focus start point.
    await page.keyboard.press('Tab');
    const focus = await page.evaluate(() => {
      const el = document.activeElement;
      if (!el || el === document.body) return null;
      const style = getComputedStyle(el);
      return { tag: el.tagName, className: el.className, outlineStyle: style.outlineStyle, outlineWidth: style.outlineWidth, boxShadow: style.boxShadow };
    });
    record(`keyboardFocusVisible:${tag}`, focus && (focus.outlineStyle !== 'none' || (focus.boxShadow && focus.boxShadow !== 'none')), focus);

    const details = await page.evaluate(() => {
      const found = [...document.querySelectorAll('details')].findIndex(d => d.querySelector('summary')?.checkVisibility());
      return { count: document.querySelectorAll('details').length, index: found };
    });
    if (details.count === 0) record(`detailsKeyboard:${tag}`, true, 'no details on the page');
    else if (details.index === -1) record(`detailsKeyboard:${tag}`, false, { ...details, note: 'every summary is hidden at this viewport' });
    else {
      const summary = page.locator('details').nth(details.index).locator('summary').first();
      const identity = await summary.evaluate(el => ({ text: el.innerText.trim(), parentClass: el.parentElement.className }));
      await summary.focus();
      await page.keyboard.press('Enter'); await pause(page);
      const opened = await page.locator('details').nth(details.index).evaluate(el => el.open);
      await page.keyboard.press('Enter'); await pause(page);
      const closed = !(await page.locator('details').nth(details.index).evaluate(el => el.open));
      record(`detailsKeyboard:${tag}`, opened && closed, { ...identity, opened, closed });
    }

    if (headerSelector) {
      const settled = await scroll(page, 800);
      const header = await box(page, headerSelector);
      const pinned = Math.abs(header.top) <= 1;
      const hidden = header.bottom <= 0 && ['sticky', 'fixed'].includes(header.position);
      record(`stickyHeader:${tag}`, settled && (pinned || hidden), { settled, mode: header.missing ? 'selector not found' : pinned ? 'pinned' : hidden ? 'hides on scroll' : 'scrolled away', ...header });
    }

    if (anchor) {
      const reset = await scroll(page, 0);
      await page.evaluate(id => { location.hash = `#${id}`; }, anchor);
      await pause(page); await pause(page);
      const settled = await scrollStopped(page, anchor) && reset;
      const target = await box(page, `#${anchor}`);
      const header = headerSelector ? await box(page, headerSelector) : { bottom: 0 };
      const floor = Math.max(0, header.bottom || 0);
      record(`anchorOffset:${tag}`, settled && !target.missing && target.top >= floor - 1, { settled, targetTop: target.top, headerBottom: header.bottom, floor, missing: target.missing ?? null });
    }

    if (outbound) {
      const links = await page.locator('a[href]').evaluateAll((all, host) => all
        .map(a => a.href)
        .filter(href => { try { const h = new URL(href).hostname; return h === host || h.endsWith(`.${host}`); } catch { return false; } })
        .map(href => ({ href, hasUtmSource: new URL(href).searchParams.has('utm_source') })), outbound);
      record(`outboundAttribution:${tag}`, links.length > 0 && links.every(l => l.hasUtmSource), links);
    }

    await page.evaluate(() => scrollTo(0, document.scrollingElement.scrollHeight));
    await pause(page);
    const settled = await scrollStopped(page);
    const overflowBottom = await overflow(page);
    record(`noOverflow:${tag}`, settled && [overflowTop, overflowBottom].every(v => v.scrollWidth <= v.innerWidth), { settled, top: overflowTop, bottom: overflowBottom });
    await shoot(page, `full-${tag}.png`, true);

    if (article) { route = article; await page.goto(new URL(article, url).href); await settle(page); }
    record(`consoleClean:${tag}`, errors.length === 0, errors);
    await context.close();
  })),
  newRun('reducedMotion', async ({ browser, record }) => {
    const reduced = await browser.newContext({ viewport: first, deviceScaleFactor: 2, reducedMotion: 'reduce' });
    const reducedPage = await reduced.newPage();
    await reducedPage.goto(url); await settle(reducedPage);
    const motion = await reducedPage.evaluate(() => ({
      running: document.getAnimations().filter(a => a.playState === 'running').map(a => a.animationName ?? a.constructor.name),
      textLength: document.body.innerText.length,
    }));
    record('reducedMotion', motion.running.length === 0 && motion.textLength > 200, motion);
    await reduced.close();
  }),
  newRun('noJs', async ({ browser, record }) => {
    const noJs = await browser.newContext({ viewport: first, deviceScaleFactor: 2, javaScriptEnabled: false });
    const noJsPage = await noJs.newPage();
    await noJsPage.goto(url); await noJsPage.waitForTimeout(650);
    const stateWithoutJs = {
      textLength: (await noJsPage.locator('body').innerText()).length,
      h1Visible: await noJsPage.locator('h1').first().evaluate(el => el.checkVisibility()),
    };
    record('noJs', stateWithoutJs.textLength > 200 && stateWithoutJs.h1Visible, stateWithoutJs);
    await noJs.close();
  }),
];

const failures = [];
const queue = runs.values();
// More pages at once would starve each other of frames; four covers the default viewports.
await Promise.all(Array.from({ length: 4 }, async () => {
  for (const run of queue) await run.start().catch(error => failures.push(`${run.label}: ${error.stack}`));
}));

const screenshots = [];
for (const { path, image } of runs.flatMap(run => run.shots)) {
  try { writeFileSync(path, image); screenshots.push(path); } catch (error) { failures.push(`screenshot: ${error.stack}`); }
}
const checks = Object.assign({}, ...runs.map(run => run.checks));
if (failures.length) checks.executionComplete = { pass: false, value: { error: failures.join('\n\n') } };
const report = { url, checks, screenshots };
writeFileSync(resolve(out, 'checks.json'), `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify(report, null, 2));
if (Object.values(checks).some(check => !check.pass)) process.exitCode = 1;
