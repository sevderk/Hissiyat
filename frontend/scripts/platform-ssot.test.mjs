import assert from 'node:assert/strict';
import {readdirSync, readFileSync, statSync} from 'node:fs';
import {join, resolve} from 'node:path';
import test from 'node:test';

const SRC_ROOT = resolve(import.meta.dirname, '../src');
const MSG_ROOT = resolve(import.meta.dirname, '../messages');

function walkFiles(dir, exts) {
  const out = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    const st = statSync(full);
    if (st.isDirectory()) {
      out.push(...walkFiles(full, exts));
    } else if (exts.some(ext => entry.endsWith(ext))) {
      out.push(full);
    }
  }
  return out;
}

test('Platform-wide zero decorative emoji invariant across frontend/src and messages', () => {
  const emojiRe = /[\u2605\u2606\u2696\u26A1\u2726\u2728\u2729\uD83C-\uDBFF]/;
  const files = [
    ...walkFiles(SRC_ROOT, ['.ts', '.tsx']),
    ...walkFiles(MSG_ROOT, ['.json']),
  ];
  const violations = [];
  for (const file of files) {
    const content = readFileSync(file, 'utf8');
    if (emojiRe.test(content)) {
      violations.push(file);
    }
  }
  assert.deepEqual(violations, [], `Decorative emojis found in: ${violations.join(', ')}`);
});

test('Platform-wide SSOT CollectiveDiscourseCard wired across all 4 discourse surfaces', () => {
  const liveDiscourse = readFileSync(join(SRC_ROOT, 'components/live-discourse.tsx'), 'utf8');
  const unified360 = readFileSync(join(SRC_ROOT, 'components/unified-360.tsx'), 'utf8');
  const liveCompare = readFileSync(join(SRC_ROOT, 'components/live-compare.tsx'), 'utf8');
  const monthlyPulse = readFileSync(join(SRC_ROOT, 'components/monthly-pulse.tsx'), 'utf8');

  assert.ok(liveDiscourse.includes('export function CollectiveDiscourseCard'));
  assert.ok(liveDiscourse.includes('<CollectiveDiscourseCard'));
  assert.ok(unified360.includes('<CollectiveDiscourseCard'));
  assert.ok(liveCompare.includes('<CollectiveDiscourseCard'));
  assert.ok(monthlyPulse.includes('<CollectiveDiscourseCard'));

  // All 4 surfaces wire ExcerptTranslateControl
  for (const [name, src] of [
    ['live-discourse', liveDiscourse],
    ['unified-360', unified360],
    ['live-compare', liveCompare],
    ['monthly-pulse', monthlyPulse],
  ]) {
    assert.ok(src.includes('ExcerptTranslateControl'), `${name} must wire ExcerptTranslateControl`);
  }

  // Zero runtime Intl.DisplayNames in country label formatting
  const trendsLib = readFileSync(join(SRC_ROOT, 'lib/trends-live.ts'), 'utf8');
  const worldGeoLib = readFileSync(join(SRC_ROOT, 'lib/world-geo.ts'), 'utf8');
  assert.ok(!trendsLib.includes('Intl.DisplayNames'));
  assert.ok(!worldGeoLib.includes('Intl.DisplayNames'));
});

test('Platform-wide CSS removes legacy pastoral green gradients from Event Analyst & Discourse panels', () => {
  const css = readFileSync(join(SRC_ROOT, 'app/globals.css'), 'utf8');
  assert.ok(!css.includes('#fafdfb'));
  assert.ok(!css.includes('#f3faf6'));
  assert.ok(!css.includes('#163d30'));
  assert.ok(!css.includes('#164234'));
  assert.ok(css.includes('.pulse-collective-card.is-compact'));
  assert.ok(css.includes('.ui-inline-icon'));
});
