import assert from 'node:assert/strict';
import {test} from 'node:test';
import {polisLicense, projectPolisResult} from '../src/lib/polis-research.ts';
import {polisRevision, polisSource} from '../src/lib/research-interpretation.ts';

function result(real = false) {
  const statement = real ? 91 : 1;
  const source = real ? 'polis' : 'polis_fixture';
  const scope = {source, mode: 'event', query: real ? 'pest control' : 'public gardens', start_date: '2019-08-04', end_date: '2019-09-22'};
  const counts = {agree: 3, disagree: 2, pass: 1, responses: 6};
  const row = {id: statement, text: 'Fictional export statement.', vote_status: 'verified', counts, published_at: '2019-09-01T12:00:00+00:00', author: 'PRIVATE_FIXTURE'};
  const doc = {fictional: !real, examined: 4, eligible: 1, respondents: 6, selected: [row], geography: 'UNKNOWN',
    source: real ? polisSource : null, revision: real ? polisRevision : null, license: real ? polisLicense : null};
  const facts = [{id: 'E01', metric: 'polis_coverage', unit: 'metadata', kind: 'observed', denominator: null,
    values: {examined: 4, eligible: 1, selected: 1, respondents: 6}, method: 'bounded_polis_statements'},
  {id: 'E02', metric: 'polis_votes', kind: 'observed', values: {statement, ...counts}, denominator: 6,
    unit: 'responses', method: 'reconciled_export_votes'},
  {id: 'E03', metric: 'polis_limits', kind: 'insufficient', values: {}, denominator: null,
    unit: 'metadata', method: 'self_selected_historical_respondents'}];
  const evidence_package = {package_id: 'b'.repeat(32), version: 'research_evidence_v1', created_at: '2026-11-19T00:00:00Z',
    scope: {...scope, family: 'opinion_votes', date_unit: 'day', geography: 'UNKNOWN',
      requested_geography: null, language_filter: null, content: null, analyzed_documents: 0},
    fictional: !real, status: 'exploratory', source_reference: doc.source, facts};
  return {scope, polis_document: doc, evidence_package};
}

test('projects licensed opinion evidence with separate statement and participant denominators', () => {
  for (const input of [result(), result(true)]) {
    const projected = projectPolisResult(input);
    assert.equal(projected.evidence_package.facts[1].denominator, 6);
    assert.equal(projected.polis_document.respondents, 6);
    assert.equal(projected.polis_document.selected.length, 1);
    assert.ok(!JSON.stringify(projected).includes('PRIVATE_FIXTURE'));
  }
});

test('rejects inconsistent vote totals or evidence identities, false geography and unsupported attribution', () => {
  for (const fault of [
    r => {r.evidence_package.facts[1].values.statement = 6;},
    r => {r.evidence_package.facts[1].values.agree = 40;},
    r => {r.polis_document.selected[0].counts.responses = 7;},
    r => {r.polis_document.selected[0].published_at = '2024-02-01T12:00:00+00:00';},
    r => {r.polis_document.geography = 'NZ';},
    r => {r.polis_document.revision = 'wrong';},
    r => {r.polis_document.selected[0].text = 'https://example.invalid';},
    r => {r.polis_document.license = 'https://example.invalid';},
  ]) {
    const input = result(true);
    fault(input);
    assert.equal(projectPolisResult(input), null);
  }
});
