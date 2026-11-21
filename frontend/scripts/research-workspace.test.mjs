import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {parseCsvStudy} from '../src/lib/imported-evidence.ts';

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
