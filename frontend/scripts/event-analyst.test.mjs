import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {eventAnalystCopy, formatPeakLagText} from '../src/lib/event-analyst.ts';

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
  assert.ok(routeSrc.includes("workspaceProtocol = 'research-workspace-v11'"));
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
