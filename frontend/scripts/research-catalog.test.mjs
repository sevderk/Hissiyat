import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {catalog, isSourceId, makeCatalog, matchCatalogTopic, navigationContext, questions} from '../src/lib/research-catalog.ts';
import {emptyJourney, isResearchMethod, readJourneyInput} from '../src/lib/research-journey-scope.ts';

test('topic discovery accepts bounded bilingual synonyms and refuses contemporary AI experiences', () => {
  assert.deepEqual(matchCatalogTopic('  Asgari  ÜCRET  '), ['text']);
  assert.deepEqual(matchCatalogTopic('YAPAY ZEKÂ'), ['interest']);
  assert.deepEqual(matchCatalogTopic('pest control'), ['opinion']);
  assert.deepEqual(matchCatalogTopic('contemporary AI experiences'), []);
  assert.deepEqual(matchCatalogTopic('güncel yapay zekâ deneyimleri'), []);
  assert.equal(isSourceId('__proto__'), false);
});

test('Google access, local configuration and usable execution are distinct', () => {
  for (const current of ['unknown', {credential_configured: false, scope_armed: false},
    {credential_configured: true, scope_armed: true}]) {
    const local = makeCatalog(true, current);
    assert.equal(local.trends.account, 'verified');
    assert.equal(local.trends.semantics, 'unverified');
    assert.equal(local.trends.display, 'unverified');
    assert.equal(local.trends.execution, 'b2_pending');
    assert.equal(local.trends.preferredWhenEligible, true);
    assert.equal(local.sources.find(source => source.id === 'trends').next, null);
    assert.equal(local.sources.find(source => source.id === 'explore').status, 'input_required');
  }
  const armed = makeCatalog(true, {credential_configured: true, scope_armed: true});
  assert.equal(armed.trends.credential, 'configured');
  assert.equal(armed.trends.authorization, 'armed');
});

test('read-only view offers prepared cases without private execution actions', () => {
  const result = makeCatalog(false, 'read_only');
  assert.deepEqual(result.sources.filter(source => source.next).map(source => source.id), ['polis', 'civil']);
  assert.equal(result.trends.execution, 'read_only');
});

test('Wikimedia is a distinct local workflow and language switching retains its form', () => {
  const local = makeCatalog(true, 'unknown').sources.find(item => item.id === 'pageviews');
  assert.equal(local.status, 'ready');
  assert.equal(local.next, '/research?preset=pageviews');
  assert.equal(makeCatalog(false, 'read_only').sources.find(item => item.id === 'pageviews').next, null);
  assert.equal(navigationContext('/research', new URLSearchParams('preset=pageviews'), '').query.preset, 'pageviews');
});

test('language switching retains cross-source research without carrying private query state', () => {
  const search = new URLSearchParams('preset=cross&file=fictional-private-file');
  assert.deepEqual(navigationContext('/research', search, ''), {
    pathname: '/research', query: {preset: 'cross'}, hash: undefined,
  });
});

test('a research draft keeps short Unicode questions and a separate bounded article and date scope', () => {
  const input = {question: 'maç', start: '2026-10-01', end: '2026-11-18', article: 'Futbol', secondArticle: 'Türkiye', edition: 'tr'};
  assert.deepEqual(readJourneyInput(JSON.stringify({...input, csvBase64: 'disallowed'})), input);
  assert.deepEqual(readJourneyInput('corrupted session value'), emptyJourney);
  assert.equal(isResearchMethod('wiki-compare'), true);
  assert.equal(isResearchMethod('trends'), false);
  assert.equal(navigationContext('/research', new URLSearchParams('preset=wiki-compare'), '').query.preset, 'wiki-compare');
});

test('language navigation keeps only the route-specific context and public anchors', () => {
  const search = new URLSearchParams('view=cases&question=text&preset=untrusted&token=fictional');
  assert.deepEqual(navigationContext('/research', search, '#compatible-sources'), {
    pathname: '/research', query: {question: 'text'}, hash: '#compatible-sources',
  });
  assert.deepEqual(navigationContext('/catalog', search, '#private'), {
    pathname: '/catalog', query: {view: 'cases'}, hash: undefined,
  });
  assert.deepEqual(navigationContext('/research', new URLSearchParams('preset=explore&preset=explore'), ''), {
    pathname: '/research', query: {}, hash: undefined,
  });
  assert.equal(navigationContext('/methods', search, '#historical-methods').hash, '#historical-methods');
  assert.deepEqual(navigationContext('/research/civil-pilot', new URLSearchParams('study=topics&path=private'), ''), {
    pathname: '/research/civil-pilot', query: {study: 'topics'}, hash: undefined,
  });
  assert.deepEqual(navigationContext('/research', new URLSearchParams('preset=text&collection=civil&code=fictional'), ''), {
    pathname: '/research', query: {preset: 'text', collection: 'civil'}, hash: undefined,
  });
  assert.deepEqual(navigationContext('/research', new URLSearchParams('preset=explore&collection=civil'), '').query, {preset: 'explore'});
  assert.deepEqual(navigationContext('/research', new URLSearchParams('question=interest&mode=rising_queries&term=private'),
    '#trends-workbench'), {pathname: '/research', query: {question: 'interest', mode: 'rising_queries'}, hash: '#trends-workbench'});
});

test('both languages cover every catalog source, capability status and question', () => {
  const flatten = (value, prefix = '') => Object.entries(value).flatMap(([key, entry]) =>
    typeof entry === 'string' ? [prefix + key] : flatten(entry, prefix + key + '.'));
  const read = locale => JSON.parse(readFileSync(new URL(`../messages/research-${locale}.json`, import.meta.url), 'utf8'));
  const [tr, en] = [read('tr'), read('en')];
  assert.deepEqual(flatten(tr).sort(), flatten(en).sort());
  for (const copy of [tr, en]) {
    assert.deepEqual(Object.keys(copy.sources).sort(), Object.keys(catalog).sort());
    assert.deepEqual(Object.keys(copy.questions).sort(), [...questions].sort());
    assert.ok(Object.values(copy.status).every(Boolean));
  }
});
