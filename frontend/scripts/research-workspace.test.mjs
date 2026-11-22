import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {parseCsvStudy} from '../src/lib/imported-evidence.ts';
import {resolveExploreImport} from '../src/lib/trends-csv.ts';
import {normalizeWikiTitle, validWikiTitle, wikiSelectedArticles} from '../src/lib/wiki-pageviews.ts';

const fixture = readFileSync(new URL('./fixtures/fictional-trends-comparison.csv', import.meta.url));
const hash = data => createHash('sha256').update(data).digest('hex');
const url = 'https://trends.google.com/trends/explore?date=2025-01-05%202025-02-16&geo=US%2CCA&q=career+planning%2Ccareer+planning';

test('one server parse produces aligned display series and separate evidence source summaries', () => {
  const data = parseCsvStudy(fixture.toString('base64'), url, hash);
  assert.deepEqual(data.series.map(item => item.region), ['US', 'CA']);
  for (const [index, summary] of data.summaries.entries()) {
    const points = data.series[index].points;
    assert.equal(summary.region, data.series[index].region);
    assert.equal(summary.sha256, hash(fixture));
    assert.equal(summary.observations, points.length);
    assert.equal(summary.suppressed, points.filter(point => point.status === 'suppressed').length);
    assert.equal(summary.missing, points.filter(point => point.status === 'missing').length);
  }
  assert.ok(!JSON.stringify(data).includes('base64'));
});

test('the server parser rejects a mismatched source and malformed upload', () => {
  assert.throws(() => parseCsvStudy(fixture.toString('base64'), url.replace('US%2CCA', 'US%2CTR'), hash), {message: 'geography_mismatch'});
  assert.throws(() => parseCsvStudy('x%%', url, hash), {message: 'file'});
});

test('the server independently rederives a file-only scope, preserves its digest, and rejects client changes', () => {
  const bytes = Buffer.from('Time,kurgusal altın\n2025-10-31,21\n2025-11-01,32');
  const {scope} = resolveExploreImport(bytes.toString(), {declaredRegion: 'TR'});
  const parsed = parseCsvStudy(bytes.toString('base64'), scope, hash);
  assert.equal(parsed.summaries[0].url, null);
  assert.equal(parsed.summaries[0].sha256, hash(bytes));
  assert.equal(parsed.summaries[0].first_period, scope.start);
  for (const change of [{start: '2025-11-01'}, {term: 'başka terim'}, {geography_source: 'file'},
    {reference_kind: 'original'}]) {
    assert.throws(() => parseCsvStudy(bytes.toString('base64'), {...scope, ...change}, hash),
      {message: change.geography_source ? 'geography_required' : 'csv_scope_mismatch'});
  }
});

test('a verified comparison displays an ambiguous article only after its own candidate is chosen', () => {
  const driver = {title: 'Example Driver (racing driver)', requested_title: 'Example Driver', page_id: 112,
    article_url: 'https://en.wikipedia.org/wiki/Example_Driver_(racing_driver)'};
  const opponent = {title: 'Example Teammate', requested_title: 'Example Teammate', page_id: 113,
    article_url: 'https://en.wikipedia.org/wiki/Example_Teammate'};
  const preview = {articles: [], resolved_at: '2025-01-09T00:00:00Z', slots: [
    {field: 'title', requested_title: driver.requested_title, status: 'choice_required', candidates: [driver]},
    {field: 'second_title', requested_title: opponent.requested_title, status: 'resolved', article: opponent},
  ]};
  assert.deepEqual(wikiSelectedArticles(preview, {}), []);
  assert.deepEqual(wikiSelectedArticles(preview, {title: opponent.page_id}), []);
  assert.deepEqual(wikiSelectedArticles(preview, {title: driver.page_id}), [driver, opponent]);
  const unavailable = {...preview, slots: [...preview.slots.slice(0, 1),
    {field: 'second_title', requested_title: opponent.requested_title, status: 'not_found'}]};
  assert.deepEqual(wikiSelectedArticles(unavailable, {title: driver.page_id}), []);
});

test('article-name checks accept short normalized Turkish titles and reject paths or fragments', () => {
  assert.equal(normalizeWikiTitle('  O\u0308n_ Yazı  '), 'Ön Yazı');
  assert.ok(validWikiTitle(normalizeWikiTitle('maç')));
  assert.ok(validWikiTitle('İTÜ'));
  assert.ok(!validWikiTitle('  '.trim()));
  assert.ok(!validWikiTitle('Başlık#Bölüm'));
  assert.ok(!validWikiTitle('https://tr.wikipedia.org/wiki/Maç'));
});
