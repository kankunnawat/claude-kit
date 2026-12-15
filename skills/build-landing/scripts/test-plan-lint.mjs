import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';

const script = fileURLToPath(new URL('./plan-lint.mjs', import.meta.url));
const dir = mkdtempSync(join(tmpdir(), 'plan-lint-'));
after(() => rmSync(dir, { recursive: true }));
writeFileSync(join(dir, 'small.md'), 'body { font-size: 10px; }\n');
writeFileSync(join(dir, 'clean.md'), 'body { font-size: 17px; }\n');

function run(...args) {
  const result = spawnSync(process.execPath, [script, ...args], { cwd: dir, encoding: 'utf8' });
  if (result.error) throw result.error;
  return result;
}

for (const option of ['--min', '--body']) {
  for (const value of [undefined, 'invalid', '12px', '--astro', '--help', 'Infinity', '1e999', '', '  ']) {
    const label = value === undefined ? '<missing>' : JSON.stringify(value);
    test(`${option} rejects ${label} before reading the plan`, () => {
      const args = value === undefined ? [option] : [option, value];
      const plan = option === '--min' ? 'small.md' : 'clean.md';
      for (const path of [plan, 'absent.md']) {
        const result = run(path, ...args);
        assert.equal(result.status, 1);
        assert.equal(result.stdout, '');
        assert.equal(result.stderr, `${option} expects a finite number, got ${label}\n`);
      }
    });
  }
}

test('both the default minimum and --min 12 fail a 10px font', () => {
  for (const args of [[], ['--min', '12']]) {
    const result = run('small.md', ...args);
    assert.equal(result.status, 1);
    assert.equal(result.stdout, 'small.md:1  FAIL  10px font size is below the 12px floor\n\n1 FAIL, 0 CONFIRM\n');
    assert.equal(result.stderr, '');
  }
});

test('a valid option without a plan keeps the missing file error', () => {
  const result = run('--min', '12');
  assert.equal(result.status, 1);
  assert.equal(result.stdout, '');
  assert.equal(result.stderr, 'no plan file given\n');
});

test('a lower minimum reports the default body size until --body overrides it', () => {
  const result = run('small.md', '--min', '9.5');
  assert.equal(result.status, 0);
  assert.match(result.stdout, /CONFIRM  10px font size is under body 17px:/);
  assert.equal(result.stderr, '');
  for (const args of [['clean.md'], ['small.md', '--min', '10', '--body', '10']]) {
    const clean = run(...args);
    assert.equal(clean.status, 0);
    assert.equal(clean.stdout, '\n0 FAIL, 0 CONFIRM\n');
    assert.equal(clean.stderr, '');
  }
});

test('usage succeeds with --help and fails without arguments', () => {
  const help = run('--help');
  assert.equal(help.status, 0);
  assert.match(help.stdout, /^Usage:\n  plan-lint\.mjs /);
  assert.equal(help.stderr, '');
  const empty = run();
  assert.equal(empty.status, 1);
  assert.equal(empty.stdout, help.stdout);
  assert.equal(empty.stderr, '');
});
