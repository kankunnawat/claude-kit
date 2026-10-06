// Smallest check that fails if lint.mjs stops reading pages or stops guarding against a transcribed .md.
//   node lint.test.mjs
import { spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const here = dirname(fileURLToPath(import.meta.url));
const lint = (...args) => { const r = spawnSync('node', [join(here, 'lint.mjs'), ...args], { encoding: 'utf8' }); return { code: r.status, out: r.stdout + r.stderr }; };
const errorsOf = (out) => out.split('\n').filter((l) => l.trim().startsWith('✗ ') && !/error\(s\)/.test(l));

// 1. Both templates fail on exactly one error: the .foot placeholder.
for (const t of ['card.html', 'review.html']) {
  const r = lint(join(here, t));
  assert.equal(r.code, 1, `${t} should exit 1`);
  assert.equal(errorsOf(r.out).length, 1, `${t} should have one error:\n${r.out}`);
  assert.match(errorsOf(r.out)[0], /\.foot does not name the \.md/);
}

// 2. A card with a real footer and a sibling .md passes; the same page with the .md's headings copied in fails.
const dir = mkdtempSync(join(tmpdir(), 'lint-'));
try {
  const md = '# Topic\n\n## Goal\n\n## Approach\n\n## Steps\n\n## Not yet specified\n\nNone.\n\n## Out of scope\n\nNothing.\n';
  writeFileSync(join(dir, 'topic.md'), md);
  const card = readFileSync(join(here, 'card.html'), 'utf8').replace('[path to the .md]', 'docs/plans/topic.md');
  writeFileSync(join(dir, 'topic.html'), card);
  const ok = lint(join(dir, 'topic.html'));
  assert.equal(ok.code, 0, `clean card should pass:\n${ok.out}`);

  const mirror = card.replace('<div class="foot">', '<section><h2>Goal</h2><h2>Approach</h2><h2>Steps</h2></section>\n<div class="foot">');
  writeFileSync(join(dir, 'topic.html'), mirror);
  const bad = lint(join(dir, 'topic.html'));
  assert.equal(bad.code, 1, 'mirrored headings should fail');
  assert.ok(errorsOf(bad.out).some((l) => /repeat \.md headings/.test(l)), `copy guard should fire:\n${bad.out}`);

  // 3. --root: a cited path that does not exist is an error; one that exists is not.
  const cited = card.replace('[path/to/file.ts:12]', 'src/real.ts:1').replace('[path/to/file.ts:40]', 'src/missing.ts:3');
  writeFileSync(join(dir, 'topic.html'), cited);
  mkdirSync(join(dir, 'src')); writeFileSync(join(dir, 'src', 'real.ts'), 'export {}\n');
  const r = lint(join(dir, 'topic.html'), '--root', dir);
  assert.equal(r.code, 1);
  const pathErrs = errorsOf(r.out).filter((l) => /cited path not found/.test(l));
  assert.equal(pathErrs.length, 1, r.out);
  assert.match(pathErrs[0], /src\/missing\.ts:3/);

  // 4. Route-group and dynamic segments are real paths too.
  const grouped = card.replace('[path/to/file.ts:12]', 'app/(auth)/[id]/page.tsx:1').replace('[path/to/file.ts:40]', 'app/(auth)/gone.tsx:1');
  writeFileSync(join(dir, 'topic.html'), grouped);
  mkdirSync(join(dir, 'app', '(auth)', '[id]'), { recursive: true }); writeFileSync(join(dir, 'app', '(auth)', '[id]', 'page.tsx'), 'export {}\n');
  const g = lint(join(dir, 'topic.html'), '--root', dir);
  const gErrs = errorsOf(g.out).filter((l) => /cited path not found/.test(l));
  assert.equal(gErrs.length, 1, g.out);
  assert.match(gErrs[0], /\(auth\)\/gone\.tsx:1/);

  // 5. A page without a decide card fails; a page dated before the contract is skipped unless --all.
  writeFileSync(join(dir, 'topic.html'), card.replace(/<section class="card decide">[\s\S]*?<\/section>/, ''));
  const nd = lint(join(dir, 'topic.html'));
  assert.equal(nd.code, 1); assert.ok(errorsOf(nd.out).some((l) => /no \.decide card/.test(l)), nd.out);
  writeFileSync(join(dir, '2026-09-01-old.md'), md); writeFileSync(join(dir, '2026-09-01-old.html'), '<h1>Old page</h1>');
  const old = lint(join(dir, '2026-09-01-old.html'));
  assert.equal(old.code, 0, old.out); assert.match(old.out, /skipped: .*predates the page contract/);
  assert.equal(lint(join(dir, '2026-09-01-old.html'), '--all').code, 1, 'old page with --all should lint and fail');
} finally { rmSync(dir, { recursive: true, force: true }); }

console.log('lint.test.mjs: ok');
