import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import test from 'node:test';
import {interpretationVersion, projectAIInterpretation, projectEvidencePackage} from '../src/lib/research-interpretation.ts';

// Every value below belongs to an explicitly fictional protocol fixture.
const scope = {source: 'lemmy_fixture', family: 'discussion', mode: 'event', query: 'fictional library',
  start_date: '2026-11-05', end_date: '2026-11-16', date_unit: 'day', geography: 'UNKNOWN',
  requested_geography: null, language_filter: 'en', content: 'mixed', analyzed_documents: 16};
const input = {package_id: 'a'.repeat(32), version: 'research_evidence_v1', created_at: '2026-11-19T10:00:00+00:00',
  scope, fictional: true, status: 'exploratory', source_reference: null, facts: [
    {id: 'E01', metric: 'sample', unit: 'documents', kind: 'observed', values: {retrieved: 19, selected: 16, analyzed: 16}, denominator: 16, method: 'source_metadata'},
    {id: 'E02', metric: 'context', unit: 'metadata', kind: 'insufficient', values: {}, denominator: null, method: 'demographics_and_article_context_unavailable'},
  ]};
const answer = [{evidence_id: 'E01', text: 'This fictional sample supports an exploratory description.'},
  {evidence_id: 'E01', text: 'The evidence is bounded by the retained sample.'},
  {evidence_id: 'E02', text: 'Article context is unavailable.'}];
const output = {package_id: input.package_id, model: 'hissiyat-qwen3-1.7b', prompt_version: interpretationVersion,
  verification: 'evidence_bound_clause_allowlist', result: {language: 'en', scope, status: 'exploratory',
    overview: answer[0], findings: [{evidence_id: 'E01', kind: 'observed', interpretation: answer[1].text}],
    uncertainties: [answer[2]], questions: [], answer}};
const legacy = {...output, prompt_version: 'research_interpretation_v1', verification: 'scope_ids_framing_and_numeric_text_checks',
  result: {...output.result, answer: undefined,
    overview: {evidence_id: 'E01', text: 'The source retrieved 16 documents and selected 19.'},
    questions: [{evidence_id: 'E02', text: 'What further context would help?'}]}};

test('evidence projection preserves source scope and excludes unknown private fields', () => {
  assert.deepEqual(projectEvidencePackage({...input, raw_text: 'FICTIONAL_PRIVATE'}), input);
  for (const mutate of [
    value => {value.scope.geography = 'TR';},
    value => {value.facts[0].values.analyzed = 99;},
    value => {value.facts[0].denominator = 99;},
    value => {value.facts[0].values.raw_text = 'FICTIONAL_PRIVATE';},
    value => {value.source_reference = 'https://example.invalid/private';},
    value => {value.facts.push(value.facts[0]);},
    value => {value.scope.end_date = '2026-02-30';},
    value => {value.fictional = false;},
  ]) {
    const changed = structuredClone(input); mutate(changed);
    assert.equal(projectEvidencePackage(changed), null);
  }
});

test('AI projection binds the report to its actual package, language and evidence framing', () => {
  const evidence = projectEvidencePackage(input);
  assert.deepEqual(projectAIInterpretation(output, evidence, 'en'), output);
  for (const mutate of [
    value => {value.package_id = 'b'.repeat(32);},
    value => {value.result.scope.analyzed_documents = 999;},
    value => {value.result.scope.start_date = '2025-01-01';},
    value => {value.result.scope.geography = 'TR';},
    value => {value.result.scope.source = 'lemmy';},
    value => {value.result.findings[0].evidence_id = 'E99';},
    value => {value.result.findings[0].kind = 'exploratory';},
    value => {value.result.language = 'tr';},
    value => {value.result.questions.push({evidence_id: 'E02', text: 'What further context would help?'});},
    value => {delete value.result.answer;},
    value => {value.verification = legacy.verification;},
    value => {value.prompt_version = 'research_interpretation_v3';},
  ]) {
    const changed = structuredClone(output); mutate(changed);
    assert.equal(projectAIInterpretation(changed, evidence, 'en'), null);
  }
});

test('model headers, raw responses and arbitrary fields never enter the projected report', () => {
  const changed = structuredClone(output);
  const marker = 'FICTIONAL_PRIVATE';
  changed.headers = marker;
  changed.result.raw = marker;
  changed.result.findings[0].raw = marker;
  assert.ok(!JSON.stringify(projectAIInterpretation(changed, projectEvidencePackage(input), 'en')).includes(marker));
});

test('a research paragraph keeps its scope and the same evidence-linked sentences', () => {
  const evidence = projectEvidencePackage(input);
  for (const mutate of [
    answer => {answer[1] = {evidence_id: 'E99', text: answer[1].text};},
    answer => {answer[1] = {...answer[1], text: 'The figure showed an unrelated measurement.'};},
    answer => {answer[1] = {...answer[1], text: 'Sentence on\nanother line.'};},
    answer => {answer.reverse();},
  ]) {
    const changed = structuredClone(output);
    mutate(changed.result.answer);
    assert.equal(projectAIInterpretation(changed, evidence, 'en'), null);
  }
});

test('legacy reports and legacy evidence cannot be presented as verified V2', () => {
  const evidence = projectEvidencePackage(input);
  assert.equal(projectAIInterpretation(legacy, evidence, 'en'), null);
  assert.equal(projectAIInterpretation({...legacy, prompt_version: interpretationVersion}, evidence, 'en'), null);
  assert.equal(projectAIInterpretation(output, evidence, 'tr'), null);
  const oldScope = {...scope, source: 'fictional'};
  assert.equal(projectAIInterpretation({...output, result: {...output.result, scope: oldScope}},
    projectEvidencePackage({...input, scope: oldScope}), 'en'), null);
});

const hook = registerHooks({resolve(specifier, context, nextResolve) {
  if (!specifier.startsWith('@/lib/')) return nextResolve(specifier, context);
  return nextResolve(new URL('../src/' + specifier.slice(2) + '.ts', import.meta.url).href, context);
}});
const {POST} = await import('../src/app/api/research-interpretation/route.ts');
const {GET: status} = await import('../src/app/api/research-interpretation/status/route.ts');
hook.deregister();
const origin = 'http://127.0.0.1:3084';
const path = '/api/research-interpretation';

function post(input = {package_id: output.package_id, language: 'en'}) {
  return POST(new Request(origin + path, {method: 'POST', headers: {host: '127.0.0.1:3084', origin,
    'content-type': 'application/json'}, body: JSON.stringify(input)}));
}

function localResearch(t) {
  for (const [key, value] of Object.entries({NODE_ENV: 'development', HISSIYAT_LOCAL_RESEARCH: '1', HISSIYAT_LOCAL_RESEARCH_PORT: '8064'})) {
    const previous = process.env[key];
    process.env[key] = value;
    t.after(() => { if (previous === undefined) delete process.env[key]; else process.env[key] = previous; });
  }
}

const capabilityHeader = 'X-Hissiyat-Interpretation-Version';

test('proxy never sends a generation POST to a stale or unknown backend', async t => {
  localResearch(t);
  for (const version of [null, legacy.prompt_version, 'research_interpretation_v3']) {
    const fetch = t.mock.method(globalThis, 'fetch', async (url, options) => {
      assert.equal(url, 'http://127.0.0.1:8064/api/v1/local/interpretation/status');
      assert.equal(options.method, 'HEAD');
      assert.equal(options.headers['X-Hissiyat-Local-Research'], '1');
      assert.equal(options.redirect, 'error');
      return new Response(null, {headers: version ? {[capabilityHeader]: version} : {}});
    });
    const response = await post();
    assert.equal(response.status, 503);
    assert.deepEqual(await response.json(), {code: 'setup_required'});
    assert.equal(fetch.mock.callCount(), 1);
    fetch.mock.restore();
  }
});

for (const [name, statusCode, body, expectedStatus, expectedCode] of [
  ['authorized V2', 200, {...output, evidence_package: input}, 200, null],
  ['legacy output after preflight', 200, {...legacy, evidence_package: input}, 422, 'invalid_model_output'],
  ['unsupported evidence', 422, {code: 'interpretation_not_supported'}, 422, 'interpretation_not_supported'],
  ['model timeout', 504, {code: 'model_timeout'}, 504, 'model_timeout'],
]) {
  test(`proxy ${name} uses a single authorized generation request and no fallback`, async t => {
    localResearch(t);
    const fetch = t.mock.method(globalThis, 'fetch', async (url, options) => {
      if (options.method === 'HEAD') return new Response(null, {headers: {[capabilityHeader]: interpretationVersion}});
      assert.equal(url, 'http://127.0.0.1:8064/api/v1/local/interpretation');
      assert.equal(options.method, 'POST');
      assert.equal(options.cache, 'no-store');
      return Response.json(body, {status: statusCode});
    });
    const response = await post();
    assert.equal(response.status, expectedStatus);
    assert.equal(response.headers.get('cache-control'), 'no-store');
    assert.deepEqual(await response.json(), expectedCode ? {code: expectedCode} : body);
    assert.deepEqual(fetch.mock.calls.map(call => call.arguments[1].method), ['HEAD', 'POST']);
  });
}

test('proxy rejects a client version override and production generation before transport', async t => {
  localResearch(t);
  const fetch = t.mock.method(globalThis, 'fetch', () => { throw new Error('Unexpected request'); });
  assert.equal((await post({package_id: input.package_id, language: 'tr', prompt_version: legacy.prompt_version})).status, 400);
  process.env.NODE_ENV = 'production';
  assert.equal((await post()).status, 404);
  assert.equal(fetch.mock.callCount(), 0);
});

test('status proxy recognizes V2 capability independently of model readiness', async t => {
  localResearch(t);
  let body = {status: 'ready'};
  t.mock.method(globalThis, 'fetch', async () => Response.json(body));
  const request = new Request(origin + path + '/status', {headers: {host: '127.0.0.1:3084'}});
  assert.deepEqual(await (await status(request)).json(), {status: 'setup_required'});
  body = {status: 'model_unavailable', prompt_version: interpretationVersion};
  assert.deepEqual(await (await status(request)).json(), body);
});
