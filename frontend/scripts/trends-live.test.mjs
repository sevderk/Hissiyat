import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {researchMethods, isResearchMethod} from '../src/lib/research-journey-scope.ts';
import {isExploreCountry} from '../src/lib/explore-geography.ts';
import {allTrendsGeographies, formatTrendsGeography, liveTrendsMonthError, validLiveTrendsTerm} from '../src/lib/trends-live.ts';

test('live Google Trends API and Wikipedia + Live Trends are first-class journey methods', () => {
  assert.ok(researchMethods.includes('trends-live'));
  assert.ok(researchMethods.includes('wiki-trends'));
  assert.ok(isResearchMethod('trends-live'));
  assert.ok(isResearchMethod('wiki-trends'));
});

test('Turkish workspace expiry label clearly states expiry rather than last access', () => {
  const tr = JSON.parse(readFileSync(new URL('../messages/workspace-tr.json', import.meta.url), 'utf8'));
  assert.equal(tr.expires, 'Geçerlilik sonu: {date}');
  assert.ok(tr.errors.trends_not_configured.includes('HISSIYAT_GOOGLE_TRENDS_API_KEY'));
});

test('live Trends validation supports flexible geographies and up to 60 months including current month', () => {
  const now = new Date('2026-11-22T12:00:00Z');
  assert.equal(liveTrendsMonthError('2026-09', '2026-11', now), null);
  assert.equal(liveTrendsMonthError('2024-01', '2026-11', now), null);
  assert.equal(liveTrendsMonthError('2026-10', '2026-09', now), 'month_order');
  assert.equal(liveTrendsMonthError('2026-11', '2026-12', now), 'month_future');
  assert.equal(liveTrendsMonthError('2020-01', '2026-11', now), 'month_limit_60');
  assert.ok(validLiveTrendsTerm('yapay zekâ'));
  assert.ok(validLiveTrendsTerm('/m/02mjmr'));
  assert.ok(!validLiveTrendsTerm('a'));
  assert.equal(formatTrendsGeography('worldwide', 'tr'), 'Dünya geneli');
  assert.equal(formatTrendsGeography('worldwide', 'en'), 'Worldwide');
});

test('Trends region list uses static deterministic TR/EN map with zero runtime Intl.DisplayNames drift (FK, CQ, etc.)', () => {
  assert.equal(isExploreCountry('CQ'), false);
  assert.ok(!allTrendsGeographies.includes('CQ'));
  // Known ICU-divergent codes resolve deterministically from the static dictionary.
  assert.equal(formatTrendsGeography('CQ', 'tr'), 'Sark');
  assert.equal(formatTrendsGeography('CQ', 'en'), 'Sark');
  assert.equal(formatTrendsGeography('FK', 'tr'), 'Falkland Adaları');
  assert.equal(formatTrendsGeography('FK', 'en'), 'Falkland Islands');

  // Assert zero runtime Intl.DisplayNames calls in region formatting & selector modules.
  for (const rel of [
    '../src/lib/trends-live.ts',
    '../src/lib/explore-geography.ts',
    '../src/components/explore-study-form.tsx',
    '../src/components/cross-study.tsx',
  ]) {
    const src = readFileSync(new URL(rel, import.meta.url), 'utf8');
    assert.ok(!src.includes('Intl.DisplayNames'), `Runtime Intl.DisplayNames must not appear in ${rel}`);
  }

  // Every <option> code in allTrendsGeographies must resolve to a non-code label in both TR and EN.
  for (const code of allTrendsGeographies) {
    if (code === 'worldwide') continue;
    const trLabel = formatTrendsGeography(code, 'tr');
    const enLabel = formatTrendsGeography(code, 'en');
    assert.ok(trLabel && trLabel !== code, `TR static label missing for ${code}: ${trLabel}`);
    assert.ok(enLabel && enLabel !== code, `EN static label missing for ${code}: ${enLabel}`);
  }
});
