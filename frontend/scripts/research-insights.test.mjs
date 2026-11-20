import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {projectInsightPlan, projectInsightReport} from '../src/lib/research-insights.ts';

const run = 'b'.repeat(32);
const id = 'c'.repeat(32);
const url = 'https://trends.google.com/trends/explore?geo=TR&q=fictional';
const dates = ['2025-01-01', '2025-01-02', '2025-01-03'];
const evidence = {package_id: id, source_reference: url, scope: {query: 'fictional', geography: 'TR'},
  facts: [{id: 'E07', metric: 'csv_origin', values: {measurement: 'request_relative_0_to_100'}}]};
const data = {term: 'fictional', url, start: dates[0], end: '2025-02-01', interval: 'daily',
  series: [{region: 'TR', points: dates.map((date, index) => ({date, status: 'observed', value: [20,65,25][index]}))}]};
const report = {version: 'research_insights_v1', run_id: run, package_id: id, priorities: null,
  scope: {source: 'google_trends_csv', geography: 'TR', start: data.start, end: data.end, interval: 'daily', unit: 'request_relative_0_to_100'},
  coverage: {total: 3, usable: 3, zero: 0, missing: 0, suppressed: 0},
  claims: [{id: 'I2', kind: 'derived', method: 'adjacent_reversal', uncertainty: 'descriptive', evidence: ['E07'], changes: [45,-40],
    periods: dates.map((date, index) => ({first: date, last: date, n: 1, value: [20,65,25][index]}))}],
  candidates: ['recurrence','context'].map(candidate => ({id: candidate, evidence: 'I2', kind: 'hypothesis', uncertainty: 'unverified'}))};

test('the deterministic panel independently checks chart values, roles, dates, denominators and source binding', () => {
  assert.ok(projectInsightReport(report, run, evidence, data));
  for (const change of [
    input => { input.claims[0].changes = [-40,45]; },
    input => { input.claims[0].periods[0].n = 3; },
    input => { input.claims[0].periods[0].first = '2025-01-02'; },
    input => { input.claims[0].evidence = ['E02']; },
    input => { input.scope.geography = 'US'; },
    input => { input.scope.source = 'google_trends'; },
    input => { input.candidates[0].kind = 'derived'; },
    input => { input.priorities = ['recurrence','persist']; },
  ]) {
    const bad = structuredClone(report);
    change(bad);
    assert.equal(projectInsightReport(bad, run, evidence, data), null);
  }
});

test('an AI plan carries only two distinct candidate IDs tied to the exact evidence, run and locale', () => {
  const valid = {version: report.version, run_id: run, package_id: id, language: 'en', model: 'hissiyat-qwen3-1.7b', priorities: ['context','recurrence']};
  assert.deepEqual(projectInsightPlan(valid, run, id, 'en'), valid);
  for (const change of [{priority: 900}, {causal: 'Invented explanation'}, {language: 'tr'}, {package_id: run},
    {priorities: ['context','context']}, {priorities: ['recurrence','invented']}]) {
    assert.equal(projectInsightPlan({...valid,...change}, run, id, 'en'), null);
  }
});

test('English and Turkish have matching nonempty insight labels', () => {
  const read = locale => JSON.parse(readFileSync(new URL(`../messages/insights-${locale}.json`, import.meta.url), 'utf8'));
  const keys = object => Object.entries(object).flatMap(([key,value]) => {
    if (typeof value === 'string') { assert.ok(value.trim()); return [key]; }
    return keys(value).map(child => `${key}.${child}`);
  }).sort();
  assert.deepEqual(keys(read('tr')), keys(read('en')));
});
