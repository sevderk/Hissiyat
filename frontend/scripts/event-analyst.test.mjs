import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {eventAnalystCopy, formatPeakLagText, mergeAnomaliesByDate} from '../src/lib/event-analyst.ts';

test('eventAnalystCopy maintains full TR/EN key parity and non-empty copy', () => {
  const trKeys = Object.keys(eventAnalystCopy.tr).sort();
  const enKeys = Object.keys(eventAnalystCopy.en).sort();
  assert.deepEqual(trKeys, enKeys);

  for (const key of trKeys) {
    const trVal = eventAnalystCopy.tr[key];
    const enVal = eventAnalystCopy.en[key];
    if (typeof trVal === 'string') {
      assert.equal(typeof enVal, 'string');
      assert.ok(trVal.trim().length > 0, `Empty TR key: ${key}`);
      assert.ok(enVal.trim().length > 0, `Empty EN key: ${key}`);
    } else {
      assert.deepEqual(Object.keys(trVal).sort(), Object.keys(enVal).sort(), `Sub-key mismatch on ${key}`);
    }
  }
  assert.ok(eventAnalystCopy.tr.keyMissingBody.includes('HISSIYAT_GEMINI_API_KEY'));
  assert.ok(eventAnalystCopy.en.keyMissingBody.includes('HISSIYAT_GEMINI_API_KEY'));
});

test('workspace TR/EN message catalogs include Gemini error messages', () => {
  const tr = JSON.parse(readFileSync(new URL('../messages/workspace-tr.json', import.meta.url), 'utf8'));
  const en = JSON.parse(readFileSync(new URL('../messages/workspace-en.json', import.meta.url), 'utf8'));
  for (const code of [
    'gemini_auth_failed', 'gemini_model_not_found', 'gemini_bad_request',
    'gemini_rate_limited', 'gemini_timeout', 'gemini_ssl_error',
    'gemini_network_error', 'gemini_blocked', 'gemini_invalid_output', 'gemini_unavailable',
  ]) {
    assert.ok(tr.errors[code]?.length > 10, `Missing TR error: ${code}`);
    assert.ok(en.errors[code]?.length > 10, `Missing EN error: ${code}`);
  }
});

test('workspace API proxy uses protocol v10, 50s analyst timeout, and forwards Gemini capabilities', () => {
  const routeSrc = readFileSync(new URL('../src/app/api/research/[...workspace]/route.ts', import.meta.url), 'utf8');
  assert.ok(routeSrc.includes("workspaceProtocol = 'research-workspace-v15'"));
  assert.ok(routeSrc.includes('explain-date'));
  assert.ok(routeSrc.includes('ai-brief'));
  assert.ok(routeSrc.includes('discourse-brief'));
  assert.ok(routeSrc.includes('50000'));
  assert.ok(routeSrc.includes('gemini_api_configured'));
  assert.ok(routeSrc.includes('gemini_model'));
});

test('formatPeakLagText always displays parenthetical peak dates in chronological order', () => {
  // Exact regression case: second series peaked 1 day BEFORE first series (Nov 1 vs Nov 2)
  const negativeLag = {
    first_series: 'Wikipedia: Kimi Antonelli',
    second_series: 'Google Trends: Formula 1',
    first_peak_date: '2026-11-02',
    second_peak_date: '2026-11-01',
    lag_days: -1,
    abs_lag_days: 1,
    lead_series: 'Google Trends: Formula 1',
  };
  const trText = formatPeakLagText(negativeLag, 'tr');
  assert.ok(trText.includes('Google Trends: Formula 1, Wikipedia: Kimi Antonelli serisinden 1 gün önce zirve yaptı'));
  assert.ok(trText.includes('(1 Kas → 2 Kas)'), `Expected chronological dates, got: ${trText}`);

  const enText = formatPeakLagText(negativeLag, 'en');
  assert.ok(enText.includes('Google Trends: Formula 1 peaked 1 day(s) before Wikipedia: Kimi Antonelli'));
  assert.ok(enText.includes('(Nov 1 → Nov 2)'), `Expected chronological dates, got: ${enText}`);

  // Positive lag: first series peaked before second series
  const positiveLag = {
    first_series: 'Series A',
    second_series: 'Series B',
    first_peak_date: '2026-09-10',
    second_peak_date: '2026-09-12',
    lag_days: 2,
    abs_lag_days: 2,
    lead_series: 'Series A',
  };
  assert.ok(formatPeakLagText(positiveLag, 'en').includes('(Sep 10 → Sep 12)'));
  assert.ok(formatPeakLagText(positiveLag, 'tr').includes('(10 Eyl → 12 Eyl)'));

  // Zero lag: same day
  const zeroLag = {
    first_series: 'ai',
    second_series: 'chat gpt',
    first_peak_date: '2026-09-21',
    second_peak_date: '2026-09-21',
    lag_days: 0,
    abs_lag_days: 0,
    lead_series: null,
  };
  assert.ok(formatPeakLagText(zeroLag, 'en').includes('same day'));
  assert.ok(formatPeakLagText(zeroLag, 'tr').includes('aynı gün'));
});

test('mergeAnomaliesByDate merges same-date Wiki+Trends peaks and keeps major peaks like 8 Kas visible', () => {
  const raw = [
    {date: '2026-11-02', value: 120000, baseline: 38700, ratio: 3.1, z_score: 6.4, kind: 'peak', series_label: 'Wikipedia'},
    {date: '2026-11-02', value: 100, baseline: 50.5, ratio: 1.98, z_score: 4.9, kind: 'peak', series_label: 'Google Trends'},
    {date: '2026-11-22', value: 94000, baseline: 39100, ratio: 2.4, z_score: 5.1, kind: 'peak', series_label: 'Wikipedia'},
    {date: '2026-11-22', value: 84, baseline: 48.8, ratio: 1.72, z_score: 4.2, kind: 'peak', series_label: 'Google Trends'},
    {date: '2026-11-28', value: 82, baseline: 49.7, ratio: 1.65, z_score: 3.9, kind: 'peak', series_label: 'Google Trends'},
    // Previously pushed off the 5-slot strip when 2 Kas and 22 Kas each occupied 2 slots!
    {date: '2026-11-08', value: 79, baseline: 49.4, ratio: 1.6, z_score: 3.7, kind: 'peak', series_label: 'Google Trends'},
    {date: '2026-11-15', value: 64000, baseline: 40000, ratio: 1.6, z_score: 3.1, kind: 'surge', series_label: 'Wikipedia'},
    {date: '2026-11-05', value: 58000, baseline: 41000, ratio: 1.41, z_score: 2.6, kind: 'surge', series_label: 'Wikipedia'},
    {date: '2026-11-19', value: 52000, baseline: 40000, ratio: 1.3, z_score: 2.3, kind: 'surge', series_label: 'Wikipedia'},
  ];

  const merged = mergeAnomaliesByDate(raw, 6);
  assert.equal(merged.length, 6);

  // Zero duplicate dates
  const dates = merged.map(m => m.date);
  assert.equal(new Set(dates).size, 6);

  // 2 Kas and 22 Kas are merged convergent dual-source pills (Wiki + Trends)
  assert.equal(merged[0].date, '2026-11-02');
  assert.equal(merged[0].is_convergent, true);
  assert.equal(merged[0].primary_series_label, undefined);
  assert.deepEqual(merged[0].entries.map(e => e.short_label), ['Wiki', 'Trends']);
  assert.deepEqual(merged[0].entries.map(e => e.ratio), [3.1, 1.98]);

  assert.equal(merged[1].date, '2026-11-22');
  assert.equal(merged[1].is_convergent, true);
  assert.deepEqual(merged[1].entries.map(e => e.short_label), ['Wiki', 'Trends']);

  // 8 Kas is cleanly preserved right alongside 2 Kas, 22 Kas, and 28 Kas!
  assert.ok(dates.includes('2026-11-08'), `Expected 2026-11-08 to stay visible, got: ${dates.join(', ')}`);
  const nov8 = merged.find(m => m.date === '2026-11-08');
  assert.equal(nov8?.is_convergent, false);
  assert.equal(nov8?.primary_series_label, 'Google Trends');
  assert.equal(nov8?.entries[0].short_label, 'Trends');
});
