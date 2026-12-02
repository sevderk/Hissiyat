import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {discourseFollowUpHref, liveDiscourseCopy, validDiscourseQuery} from '../src/lib/live-discourse.ts';
import {isResearchMethod, researchMethods} from '../src/lib/research-journey-scope.ts';

test('liveDiscourseCopy has complete TR/EN parity, 5 open sources, and 4 Hissiyat dimensions', () => {
  const trKeys = Object.keys(liveDiscourseCopy.tr).sort();
  const enKeys = Object.keys(liveDiscourseCopy.en).sort();
  assert.deepEqual(trKeys, enKeys);

  const dims = ['experience', 'need_question', 'concern_critique', 'positive_support'].sort();
  assert.deepEqual(Object.keys(liveDiscourseCopy.tr.dimensions).sort(), dims);
  assert.deepEqual(Object.keys(liveDiscourseCopy.en.dimensions).sort(), dims);

  const sources = ['bluesky', 'mastodon', 'lemmy', 'hackernews', 'wikimedia_talk'].sort();
  assert.deepEqual(Object.keys(liveDiscourseCopy.tr.sources).sort(), sources);
  assert.deepEqual(Object.keys(liveDiscourseCopy.en.sources).sort(), sources);
  assert.deepEqual(Object.keys(liveDiscourseCopy.tr.sourceNames).sort(), sources);
  assert.deepEqual(Object.keys(liveDiscourseCopy.en.sourceNames).sort(), sources);

  assert.deepEqual(
    Object.keys(liveDiscourseCopy.tr.statusLabels).sort(),
    Object.keys(liveDiscourseCopy.en.statusLabels).sort(),
  );
});

test('discourse method is first-class in ResearchJourney and follow-up links prefill query params', () => {
  assert.ok(researchMethods.includes('discourse'));
  assert.ok(isResearchMethod('discourse'));

  const wikiHref = discourseFollowUpHref('Kimi Antonelli', 'en', 'Kimi Antonelli');
  assert.equal(wikiHref, '/research?preset=discourse&topic=Kimi+Antonelli&lang=en&wiki=Kimi+Antonelli');

  const trendsHref = discourseFollowUpHref('İstanbul', 'tr');
  assert.ok(trendsHref.startsWith('/research?preset=discourse&topic='));
  assert.ok(trendsHref.includes('lang=tr'));
  assert.ok(!trendsHref.includes('wiki='));
});

test('validDiscourseQuery accepts TR/EN queries and rejects empty or control inputs', () => {
  assert.ok(validDiscourseQuery('İstanbul ulaşım'));
  assert.ok(validDiscourseQuery('AI'));
  assert.ok(!validDiscourseQuery('a'));
  assert.ok(!validDiscourseQuery('   '));
  assert.ok(!validDiscourseQuery('bad\nquery'));
});

test('workspace launcher and proxy both enforce research-workspace-v12', () => {
  const ps1 = readFileSync(new URL('../../scripts/start-workspace.ps1', import.meta.url), 'utf8');
  const route = readFileSync(new URL('../src/app/api/research/[...workspace]/route.ts', import.meta.url), 'utf8');
  assert.ok(ps1.includes("protocol = 'research-workspace-v12'"));
  assert.ok(route.includes("workspaceProtocol = 'research-workspace-v12'"));
  assert.ok(route.includes('discourse-brief'));
});
