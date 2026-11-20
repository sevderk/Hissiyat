import assert from 'node:assert/strict';
import test from 'node:test';
import {readTrendsQuestion} from '../src/lib/trends-study.ts';

test('routes the Turkish question to both supported intents and asks for missing months', () => {
  const value = readTrendsQuestion('Türkiye’de yapay zekâya yönelik arama ilgisi nasıl değişti ve hangi ilişkili aramalar öne çıktı?');
  assert.deepEqual(value.intents, ['series', 'top_queries']);
  assert.deepEqual(value.terms, ['yapay zekâ']);
  assert.equal(value.geography, 'TR');
  assert.equal(value.start, '');
});

test('keeps known-term daily series and date-specific national rankings separate', () => {
  assert.deepEqual(readTrendsQuestion('Türkiye’de “career” için günlük arama ilgisi').intents, ['historical_daily_interest']);
  const value = readTrendsQuestion('Daily trending searches in Türkiye on 2019-03-07');
  assert.deepEqual(value.intents, ['historical_trending_searches']);
  assert.equal(value.day, '2019-03-07');
  assert.equal(value.start, '');
});

test('regional interest does not silently default to history', () => {
  assert.deepEqual(readTrendsQuestion('Where is search interest in “career” higher by region?').intents, ['geography']);
});

test('preserves two quoted terms and refuses to infer public opinion', () => {
  const comparison = readTrendsQuestion('Compare “solar energy” and “wind energy”');
  assert.deepEqual(comparison.intents, ['comparison']);
  assert.deepEqual(comparison.terms, ['solar energy', 'wind energy']);
  const unsupported = readTrendsQuestion('What is public opinion about artificial intelligence?');
  assert.equal(unsupported.unsupported, true);
  assert.deepEqual(unsupported.intents, []);
});
