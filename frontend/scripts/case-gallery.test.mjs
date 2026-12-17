import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';

import {
  CASE_CATEGORIES,
  CASE_GALLERY,
  caseGalleryCopy,
  caseLive360Href,
  filterCaseGallery,
  normalizeTurkishSearch,
} from '../src/lib/case-gallery.ts';
import {
  primaryResearchMethods,
  researchMethods,
  secondaryResearchMethods,
} from '../src/lib/research-journey-scope.ts';

test('Case Study Gallery ships 12 complete, zero-missing-field bilingual cases across all 7 categories', () => {
  assert.equal(CASE_GALLERY.length, 12);
  assert.equal(CASE_CATEGORIES.length, 7);

  const ids = new Set();
  const usedCategories = new Set();
  for (const item of CASE_GALLERY) {
    assert.ok(!ids.has(item.id), `duplicate id ${item.id}`);
    ids.add(item.id);
    usedCategories.add(item.category);

    for (const loc of ['tr', 'en']) {
      assert.ok(item.title[loc].trim().length >= 4, `missing title.${loc} on ${item.id}`);
      assert.ok(item.hook[loc].trim().length >= 20, `missing hook.${loc} on ${item.id}`);
      assert.ok(item.angleBadge[loc].trim().length >= 3, `missing angleBadge.${loc} on ${item.id}`);
      assert.ok(item.whyItMatters[loc].trim().length >= 20, `missing whyItMatters.${loc} on ${item.id}`);
      assert.ok(item.patternToWatch[loc].trim().length >= 20, `missing patternToWatch.${loc} on ${item.id}`);
      assert.ok(item.suggestedComparison[loc].trim().length >= 15, `missing suggestedComparison.${loc} on ${item.id}`);
      assert.ok(item.tags[loc].length >= 3, `too few tags.${loc} on ${item.id}`);
    }
    assert.ok(item.sparkline.length >= 10);
    assert.ok(item.highlightIndex >= 0 && item.highlightIndex < item.sparkline.length);
    assert.ok(item.prefill.topic.length >= 2);
    assert.ok(item.prefill.wiki_article.length >= 2);
    assert.ok(item.prefill.language === 'tr' || item.prefill.language === 'en');
    assert.ok(['30d', '60d', '90d'].includes(item.prefill.window));
  }
  assert.equal(usedCategories.size, 7, 'all 7 categories must have at least one curated case');

  // Verify TR/EN gallery copy parity
  assert.deepEqual(Object.keys(caseGalleryCopy.tr).sort(), Object.keys(caseGalleryCopy.en).sort());
});

test('Turkish-safe gallery search matches İ/ı/Ş/ğ/ö/ü and category filtering works accurately', () => {
  assert.equal(normalizeTurkishSearch('İSTANBUL Şiddetli Yağış'), 'istanbul siddetli yagis');
  assert.equal(normalizeTurkishSearch('Ilık İklim'), 'ilik iklim');

  const istMatches = filterCaseGallery(CASE_GALLERY, {query: 'istanbul'});
  assert.ok(istMatches.some(c => c.id === 'istanbul-yagis-plato'));

  const istUpper = filterCaseGallery(CASE_GALLERY, {query: 'İSTANBUL'});
  assert.deepEqual(istUpper.map(c => c.id), istMatches.map(c => c.id));

  const cityWeather = filterCaseGallery(CASE_GALLERY, {category: 'city_weather'});
  assert.deepEqual(cityWeather.map(c => c.id), ['istanbul-yagis-plato']);

  const sports = filterCaseGallery(CASE_GALLERY, {category: 'sports'});
  assert.deepEqual(sports.map(c => c.id), ['hamilton-vs-verstappen']);

  const ai = filterCaseGallery(CASE_GALLERY, {query: 'claude', category: 'tech_ai'});
  assert.deepEqual(ai.map(c => c.id), ['chatgpt-gemini-claude']);

  const altin = filterCaseGallery(CASE_GALLERY, {query: 'altın'});
  assert.ok(altin.some(c => c.id === 'bitcoin-vs-gold'));

  const none = filterCaseGallery(CASE_GALLERY, {query: 'xyznonexistentcase999'});
  assert.equal(none.length, 0);
});

test('caseLive360Href builds a prefilled unified-360 or 2–3 topic compare research link for every curated case', () => {
  for (const item of CASE_GALLERY) {
    const href = caseLive360Href(item, 'en');
    assert.ok(href.startsWith('/research?'));
    const qs = new URLSearchParams(href.split('?')[1]);
    if (item.mode === 'compare') {
      assert.equal(qs.get('preset'), 'compare');
      if (item.prefill.topics && item.prefill.topics.length > 2) {
        assert.equal(qs.get('topics'), item.prefill.topics.join(','));
      } else {
        assert.equal(qs.get('topicA'), item.prefill.topic);
        assert.equal(qs.get('topicB'), item.prefill.topic_b);
      }
      assert.equal(qs.get('lang'), item.prefill.language);
      assert.equal(qs.get('geo'), item.prefill.geo);
      assert.equal(qs.get('days'), item.prefill.window);
    } else {
      assert.equal(qs.get('preset'), 'unified-360');
      assert.equal(qs.get('topic'), item.prefill.topic);
      assert.equal(qs.get('wiki'), item.prefill.wiki_article);
      assert.equal(qs.get('lang'), item.prefill.language);
      assert.equal(qs.get('geo'), item.prefill.geo);
      assert.equal(qs.get('window'), item.prefill.window);
    }
  }
});

test('primary method bar showcases 4-card studio modes, secondary tools are collapsible, and Fictional Research is removed', () => {
  assert.deepEqual([...primaryResearchMethods], ['unified-360', 'compare', 'geo-map']);
  assert.ok(secondaryResearchMethods.includes('trends-live'));
  assert.ok(secondaryResearchMethods.includes('discourse'));
  assert.ok(secondaryResearchMethods.includes('explore'));
  assert.ok(secondaryResearchMethods.includes('cross'));
  assert.ok(researchMethods.includes('explore'));

  const layoutSrc = readFileSync(resolve(import.meta.dirname, '../src/app/[locale]/layout.tsx'), 'utf8');
  const homeSrc = readFileSync(resolve(import.meta.dirname, '../src/app/[locale]/page.tsx'), 'utf8');
  const labSrc = readFileSync(resolve(import.meta.dirname, '../src/app/[locale]/lab/page.tsx'), 'utf8');
  const cssSrc = readFileSync(resolve(import.meta.dirname, '../src/app/globals.css'), 'utf8');
  const u360Src = readFileSync(resolve(import.meta.dirname, '../src/components/unified-360.tsx'), 'utf8');

  assert.ok(layoutSrc.includes('href="/cases"'));
  assert.ok(!homeSrc.includes('/lab?preset=community'));
  assert.ok(!homeSrc.includes('TrendsWorkbench'));
  assert.ok(!labSrc.includes('source="simulation"'));
  // Tabbed 360° UI + critical @media print all-tabs invariant
  assert.ok(u360Src.includes('role="tablist"'));
  assert.ok(u360Src.includes('role="tabpanel"'));
  assert.ok(cssSrc.includes('.u360-tab-panel[hidden]'));
  assert.ok(cssSrc.includes('font-variant-numeric: tabular-nums'));
});
