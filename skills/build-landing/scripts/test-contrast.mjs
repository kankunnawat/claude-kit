import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const script = fileURLToPath(new URL('./contrast.mjs', import.meta.url));
const dir = mkdtempSync(join(tmpdir(), 'contrast-'));
const file = join(dir, 'pairs.txt');

function check(contents) {
  writeFileSync(file, contents);
  const result = spawnSync(process.execPath, [script, '--file', file], { encoding: 'utf8' });
  if (result.error) throw result.error;
  return result;
}

try {
  const pairs = '# example\n\n#000 #fff body text\n';
  const valid = check(pairs);
  assert.equal(valid.status, 0);
  assert.equal(valid.stdout, '21.00  PASS  #000 on #fff  body text\n');
  assert.equal(valid.stderr, '');

  const incomplete = check(pairs + '  #fff  \n');
  assert.equal(incomplete.status, 1, 'missing background must exit 1');
  assert.equal(incomplete.stdout, '');
  assert.match(incomplete.stderr, /line 4\b.*#fff/);
  console.log('contrast file checks passed');
} finally {
  rmSync(dir, { recursive: true });
}
