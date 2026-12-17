import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';

import {
  PULSE_REGIONS,
  annualPeriodYear,
  formatPulseMonthShort,
  formatPulsePeriodOptionLabel,
  formatPulseShortDate,
  formatPulseViews,
  isAnnualPeriod,
  pulseCompareTopicsHref,
  pulseCopy,
  pulseUnified360Href,
  splitLabeledBullet,
} from '../src/lib/monthly-pulse.ts';
import {excerptTranslateCopy, needsExcerptTranslation} from '../src/lib/excerpt-translate.ts';

test('Monthly Pulse deterministic TR/EN labels, view/date formatting, and 2–4 topic compare URL builder', () => {
  assert.equal(PULSE_REGIONS.length, 6);
  assert.deepEqual(PULSE_REGIONS.map(r => r.id), ['global', 'TR', 'US', 'GB', 'DE', 'FR']);
  assert.deepEqual(Object.keys(pulseCopy.tr).sort(), Object.keys(pulseCopy.en).sort());

  assert.equal(formatPulseShortDate('2026-11-14', 'tr'), '14 Kas');
  assert.equal(formatPulseShortDate('2026-11-14', 'en'), 'Nov 14');
  assert.equal(formatPulseViews(1_450_000, 'tr'), '1,4M');
  assert.equal(formatPulseViews(1_450_000, 'en'), '1.4M');
  assert.equal(formatPulseViews(42_500, 'en'), '42.5K');

  const u360 = pulseUnified360Href('COP31', 'COP31', 'TR');
  const u360Qs = new URLSearchParams(u360.split('?')[1]);
  assert.equal(u360Qs.get('preset'), 'unified-360');
  assert.equal(u360Qs.get('topic'), 'COP31');
  assert.equal(u360Qs.get('lang'), 'tr');
  assert.equal(u360Qs.get('geo'), 'TR');

  const cmp2 = pulseCompareTopicsHref(['COP31', 'El Niño'], 'global');
  assert.ok(cmp2.includes('preset=compare') && cmp2.includes('topicA=COP31'));

  const cmp3 = pulseCompareTopicsHref(['ChatGPT', 'Gemini', 'Claude'], 'global');
  const cmp3Qs = new URLSearchParams(cmp3.split('?')[1]);
  assert.equal(cmp3Qs.get('preset'), 'compare');
  assert.equal(cmp3Qs.get('topics'), 'ChatGPT,Gemini,Claude');

  const cmp4 = pulseCompareTopicsHref(['Cursor', 'Antigravity', 'Codex', 'Claude Code'], 'US');
  const cmp4Qs = new URLSearchParams(cmp4.split('?')[1]);
  assert.equal(cmp4Qs.get('geo'), 'US');
  assert.equal(cmp4Qs.get('topics'), 'Cursor,Antigravity,Codex,Claude Code');
});

test('Monthly Pulse routes, v16 protocol sync, nav/home links, and zero runtime Intl.DisplayNames', () => {
  const ps1 = readFileSync(resolve(import.meta.dirname, '../../scripts/start-workspace.ps1'), 'utf8');
  const route = readFileSync(resolve(import.meta.dirname, '../src/app/api/research/[...workspace]/route.ts'), 'utf8');
  const backend = readFileSync(resolve(import.meta.dirname, '../../backend/app/core/research_workspace.py'), 'utf8');
  const layout = readFileSync(resolve(import.meta.dirname, '../src/app/[locale]/layout.tsx'), 'utf8');
  const home = readFileSync(resolve(import.meta.dirname, '../src/app/[locale]/page.tsx'), 'utf8');
  const pulseLib = readFileSync(resolve(import.meta.dirname, '../src/lib/monthly-pulse.ts'), 'utf8');
  const pulseUi = readFileSync(resolve(import.meta.dirname, '../src/components/monthly-pulse.tsx'), 'utf8');

  assert.ok(ps1.includes("protocol = 'research-workspace-v17'"));
  assert.ok(route.includes("workspaceProtocol = 'research-workspace-v17'"));
  assert.ok(backend.includes('WORKSPACE_PROTOCOL = "research-workspace-v17"'));
  assert.ok(route.includes('pulse/explain') && route.includes('pulse/stream'));
  assert.ok(route.includes('pulseQueryKeys'));

  assert.ok(layout.includes('href="/pulse"'));
  assert.ok(home.includes('href="/pulse"'));

  assert.ok(!pulseLib.includes('Intl.DisplayNames'));
  assert.ok(!pulseUi.includes('Intl.DisplayNames'));

  // M10 polish: concrete signal pills, collective AI summary first, sparse fallback, positive-only ripple peak badge
  for (const key of ['dualSignalPill', 'wikiSurgePill', 'rankingSubtitle', 'ripplePeakUnit', 'sparseVoicesNote', 'dualSourceBadge', 'collectiveHeading', 'curatedVoicesHeading', 'streamHiddenProfane']) {
    assert.ok(key in pulseCopy.tr && key in pulseCopy.en, `Missing pulseCopy key: ${key}`);
  }
  assert.equal(pulseCopy.tr.dualSignalPill, 'Çift Kaynak · Wiki + Trends');
  assert.equal(pulseCopy.en.dualSignalPill, 'Dual Signal · Wiki + Trends');
  assert.equal(pulseCopy.tr.wikiSurgePill, 'Vikipedi Zirvesi');
  assert.equal(pulseCopy.en.wikiSurgePill, 'Wikipedia Surge');
  assert.ok(pulseUi.includes('pulse-signal-pill'));
  assert.ok(!pulseUi.includes('/100'));
  assert.ok(pulseUi.includes('copy.ripplePeakUnit'));
  assert.ok(pulseUi.includes('copy.sparseVoicesNote'));
  assert.ok(pulseUi.includes('pulse-collective-summary'));
  assert.ok(pulseUi.includes('pulse-dual-source-badge'));
  assert.ok(pulseUi.includes('trends_sparkline'));
  assert.ok(pulseUi.includes('locale: uiLocale, limit: 5'));
  assert.ok(route.includes('translate-excerpts'));

  // Invisible Hissiyat bar CSS regression check (direct .hissiyat-bar-fill.is-* fill rules)
  const css = readFileSync(resolve(import.meta.dirname, '../src/app/globals.css'), 'utf8');
  assert.ok(css.includes('.hissiyat-bar-fill.is-positive_support'));
  assert.ok(css.includes('.hissiyat-bar-fill.is-concern_critique'));
  assert.ok(css.includes('.hissiyat-bar-fill.is-need_question'));
  assert.ok(css.includes('.hissiyat-bar-fill.is-experience'));

  // Excerpt translation detection & copy parity
  assert.deepEqual(Object.keys(excerptTranslateCopy.tr).sort(), Object.keys(excerptTranslateCopy.en).sort());
  assert.equal(needsExcerptTranslation(['I really think this movie is wonderful and the pacing works.'], 'tr', 'en'), true);
  assert.equal(needsExcerptTranslation(['Bu konu hakkında gerçekten çok olumlu gelişmeler var.'], 'tr', 'tr'), false);
  assert.equal(needsExcerptTranslation(['Bu konu hakkında gerçekten çok olumlu gelişmeler var.'], 'en', 'tr'), true);
  // M10 craft pass: zero emojis on /pulse & Home, editorial labels, concrete signal pills, localized Home telemetry
  const homePage = readFileSync(resolve(import.meta.dirname, '../src/app/[locale]/page.tsx'), 'utf8');
  const researchJourney = readFileSync(resolve(import.meta.dirname, '../src/components/research-journey.tsx'), 'utf8');
  assert.ok(homePage.includes('CANLI VERİ AKIŞI') && homePage.includes('Doğrulanmış Zirve'));
  assert.ok(!homePage.includes('OBSERVATORY · LIVE TELEMETRY'));
  assert.ok(!homePage.includes('(Hissiyat)'));
  assert.ok(!researchJourney.includes('(Hissiyat)'));
  assert.ok(!researchJourney.includes('★') && !researchJourney.includes('⚖'));
  assert.equal(pulseCopy.tr.eyebrow, 'AYLIK GÜNDEM NABZI');
  assert.equal(pulseCopy.tr.statCategoryDna, 'Kategori Dağılımı');
  assert.equal(pulseCopy.tr.viewWrapped, 'Özet Slayt Modu');
  assert.equal(pulseCopy.tr.dualSourceBadge, 'Vikipedi + Google Trends');
  assert.ok(!/[🌍⚡🧭📊✦💬★⚖]/.test(JSON.stringify(pulseCopy)));

  // M11: Yearly Pulse & 2026 Year in Review helpers, proxy allowlist, and UI elements
  assert.equal(isAnnualPeriod('year-2026'), true);
  assert.equal(isAnnualPeriod('year-2025'), true);
  assert.equal(isAnnualPeriod('last30'), false);
  assert.equal(isAnnualPeriod('2026-11'), false);
  assert.equal(annualPeriodYear('year-2026'), '2026');
  assert.equal(formatPulsePeriodOptionLabel('2026-03', 'tr'), 'Mart 2026');
  assert.equal(formatPulsePeriodOptionLabel('2026-03', 'en'), 'March 2026');
  assert.equal(formatPulseMonthShort('2026-11', 'tr'), 'Kas');
  assert.equal(formatPulseMonthShort('2026-11', 'en'), 'Nov');
  assert.ok(route.includes('pulse/annual-brief'));
  assert.ok(pulseUi.includes('pulse-granularity-switch'));
  assert.ok(pulseUi.includes('pulse-monthly-timeline'));
  assert.ok(pulseUi.includes('pulse-annual-brief'));
  assert.ok(css.includes('.pulse-granularity-seg') && css.includes('.pulse-timeline-grid') && css.includes('.pulse-persistence-pill'));

  // M11 editorial polish: bold labeled bullets + sharp Home hero & Pulse callout copy
  assert.deepEqual(
    splitLabeledBullet('Yılın Zirvesi: Haziran ayında 2026 FIFA Dünya Kupası öne çıktı.'),
    {label: 'Yılın Zirvesi', body: 'Haziran ayında 2026 FIFA Dünya Kupası öne çıktı.'},
  );
  assert.deepEqual(
    splitLabeledBullet('Plain sentence without a prefix label.'),
    {label: null, body: 'Plain sentence without a prefix label.'},
  );
  assert.ok(homePage.includes('İnsanlar neyi, neden merak ediyor?'));
  assert.ok(homePage.includes('Google arama ilgisini, Vikipedi okumalarını'));
  assert.ok(!homePage.includes('Google Trends aramalarını'));
  assert.ok(homePage.includes('GÜNDEM NABZI · AYLIK & YILLIK'));
  assert.ok(homePage.includes('What do people care about—and why?'));
  assert.ok(homePage.includes('PULSE · MONTHLY & YEARLY'));
  assert.ok(pulseUi.includes('brief-bullet-label'));
  assert.ok(pulseUi.includes('pulse-annual-brief-evidence'));
});
