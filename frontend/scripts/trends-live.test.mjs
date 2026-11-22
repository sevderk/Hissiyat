import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {researchMethods, isResearchMethod} from '../src/lib/research-journey-scope.ts';
import {formatTrendsGeography, liveTrendsMonthError, validLiveTrendsTerm} from '../src/lib/trends-live.ts';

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
