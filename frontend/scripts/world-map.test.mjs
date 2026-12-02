import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';

import {
  COUNTRY_NAMES,
  GEO_MAP_CLIENT_TIMEOUT_MS,
  WORLD_COUNTRIES,
  choroplethFill,
  countryLabel,
  createGeoMapLoader,
  geoMapCopy,
} from '../src/lib/world-geo.ts';
import {buildJsonExport, buildMarkdownBriefing} from '../src/lib/research-export.ts';
import {mapFetchExceptionCode, mapHttpFailureCode, workspaceCopy, workspaceMessage} from '../src/lib/research-workspace.ts';

const TRENDS_PANEL = ['TR', 'US', 'GB', 'DE', 'FR', 'IT', 'ES', 'NL', 'BR', 'CA', 'AU', 'JP', 'KR', 'IN'];
const WIKI_PRIMARY = ['TR', 'US', 'DE', 'FR', 'ES', 'IT', 'BR', 'RU', 'JP', 'KR', 'SA', 'PL', 'NL', 'ID', 'SE', 'UA'];

test('world-geo geometry covers >= 55 countries including every Trends panel and Wikipedia primary country', () => {
  assert.ok(WORLD_COUNTRIES.length >= 55, `Expected >= 55 countries, got ${WORLD_COUNTRIES.length}`);
  const byCode = new Map(WORLD_COUNTRIES.map(c => [c.code, c]));

  for (const cc of [...TRENDS_PANEL, ...WIKI_PRIMARY]) {
    assert.ok(byCode.has(cc), `Missing world SVG polygon for ${cc}`);
    assert.ok(COUNTRY_NAMES[cc]?.tr && COUNTRY_NAMES[cc]?.en, `Missing TR/EN name for ${cc}`);
  }

  for (const shape of WORLD_COUNTRIES) {
    assert.ok(shape.d.startsWith('M') && shape.d.includes('Z'), `Invalid SVG path for ${shape.code}`);
    assert.ok(Number.isFinite(shape.cx) && shape.cx >= 0 && shape.cx <= 960, `cx out of bounds for ${shape.code}`);
    assert.ok(Number.isFinite(shape.cy) && shape.cy >= 0 && shape.cy <= 470, `cy out of bounds for ${shape.code}`);
    assert.ok(countryLabel(shape.code, 'tr').length >= 2);
    assert.ok(countryLabel(shape.code, 'en').length >= 2);
  }

  // TR/EN UI copy parity
  assert.deepEqual(Object.keys(geoMapCopy.tr).sort(), Object.keys(geoMapCopy.en).sort());
});

test('choroplethFill produces valid visual tokens for idle, dark, and light intensity tiers', () => {
  assert.equal(choroplethFill(null, true), 'var(--map-land-idle)');
  assert.equal(choroplethFill(0, false), 'var(--map-land-idle)');
  const low = choroplethFill(15, true);
  const mid = choroplethFill(55, true);
  const high = choroplethFill(95, true);
  assert.ok(low.startsWith('#') && mid.startsWith('#') && high.startsWith('#'));
  assert.notEqual(low, high);
});

test('Markdown and JSON exports include Global Attention Map metrics while scrubbing raw discourse/handles', () => {
  const sampleRun = {
    id: 'run_geo_export',
    source: 'unified_360',
    status: 'completed',
    created_at: '2026-11-30T10:00:00Z',
    scope: {topic: 'Arda Güler', language: 'tr', geo: 'TR', window: '30d'},
    result: {
      kind: 'unified_360',
      data: {
        topic: 'Arda Güler',
        language: 'tr',
        geo: 'TR',
        window: '30d',
        start: '2026-10-29',
        end: '2026-11-28',
        kpis: {
          peak_attention: {
            wiki: {value: 120000, date: '2026-11-11', title: 'Arda Güler'},
            trends: {value: 95, date: '2026-11-11', term: 'Arda Güler'},
          },
          edit_bursts: {total_edits: 14, peak_day: '2026-11-11', peak_edits: 6},
          discourse_sample: 25,
          dominant_hissiyat: {id: 'positive_support', count: 10, share_percent: 40.0},
        },
        wiki: null,
        trends: null,
        wiki_edits: null,
        discourse: {
          query: 'Arda Güler',
          language: 'tr',
          sample_size: 25,
          sources_active: ['bluesky', 'mastodon'],
          hissiyat_profile: {
            dimensions: [{id: 'positive_support', count: 10, share_percent: 40.0}],
            neutral_informational_count: 15,
            neutral_informational_percent: 60.0,
            unclassified_count: 15,
          },
          themes: [{label: 'Orta saha performansı', size: 12, share_percent: 48.0, keywords: ['arda', 'pas', 'tempo']}],
          excerpts: [{source: 'bluesky', text: 'PRIVATE_RAW_EXCERPT @secret_user'}],
        },
      },
    },
  };

  const sampleGeoMap = {
    topic: 'Arda Güler',
    base_edition: 'tr',
    start: '2026-10-29',
    end: '2026-11-28',
    default_layer: 'trends',
    wikipedia: {
      status: 'ok',
      editions_discovered: 6,
      editions_active: 5,
      total_views: 75000,
      items: [
        {
          edition: 'tr',
          title: 'Arda Güler',
          country: 'TR',
          label_tr: 'Türkçe (tr.wiki)',
          label_en: 'Turkish (tr.wiki)',
          multicountry: false,
          total_views: 30000,
          mean_daily_views: 1000,
          peak_views: 4200,
          peak_day: '2026-11-11',
          observed_days: 30,
          article_url: 'https://tr.wikipedia.org/wiki/Arda_G%C3%BCler',
          rank: 1,
          share_percent: 40.0,
          intensity: 100.0,
        },
      ],
      country_map: {},
      note_tr: 'Dil sürümleri notu',
      note_en: 'Language editions note',
      spread: {index: 62.4, label: 'regional', top3_share_percent: 82.0},
    },
    trends: {
      status: 'ok',
      countries_queried: 14,
      countries_active: 7,
      items: [
        {
          country: 'TR',
          mean_score: 80.0,
          peak_score: 95.0,
          peak_day: '2026-11-11',
          observed_periods: 30,
          cadence: 'daily',
          rank: 1,
          share_percent: 38.5,
          intensity: 100.0,
        },
      ],
      country_map: {},
      note_tr: 'Trends 14 ülke notu',
      note_en: 'Trends 14-country note',
      spread: {index: 58.1, label: 'regional', top3_share_percent: 76.2},
    },
    insights: {
      spread: {index: 58.1, label: 'regional', top3_share_percent: 76.2},
      top_region: {layer: 'trends', country: 'TR', value: 80.0, share_percent: 38.5, peak_day: '2026-11-11'},
      cross_layer_contrast: {
        overlap_countries: 5,
        search_led: {country: 'TR', trends_share: 38.5, wiki_share: 26.7, gap: 11.8},
        wiki_led: {country: 'US', trends_share: 8.0, wiki_share: 32.0, gap: -24.0},
      },
    },
    collected_at: '2026-11-30T10:01:00Z',
    cached: false,
  };

  const mdTr = buildMarkdownBriefing(sampleRun, 'tr', {geoMap: sampleGeoMap});
  assert.ok(mdTr.includes('Küresel İlgi Haritası'));
  assert.ok(mdTr.includes('58,1 / 100'));
  assert.ok(mdTr.includes('Türkiye'));
  assert.ok(!mdTr.includes('PRIVATE_RAW_EXCERPT'));
  assert.ok(!mdTr.includes('@secret_user'));

  const mdEn = buildMarkdownBriefing(sampleRun, 'en', {geoMap: sampleGeoMap});
  assert.ok(mdEn.includes('Global Attention Map'));
  assert.ok(mdEn.includes('58.1 / 100'));

  const jsonExport = buildJsonExport(sampleRun, {geoMap: sampleGeoMap});
  const parsed = JSON.parse(jsonExport);
  assert.equal(parsed.global_attention_map.insights.spread.index, 58.1);
  assert.ok(!jsonExport.includes('PRIVATE_RAW_EXCERPT'));
  assert.ok(!jsonExport.includes('@secret_user'));
});

test('Obsidian Observatory SSR cookie theme (zero <script> tag), 4th 360° geo tab, Methods SVG diagram, and v12 protocol are wired cleanly', () => {
  const layoutSrc = readFileSync(resolve(import.meta.dirname, '../src/app/[locale]/layout.tsx'), 'utf8');
  const toggleSrc = readFileSync(resolve(import.meta.dirname, '../src/components/theme-toggle.tsx'), 'utf8');
  const methodsSrc = readFileSync(resolve(import.meta.dirname, '../src/app/[locale]/methods/page.tsx'), 'utf8');
  const u360Src = readFileSync(resolve(import.meta.dirname, '../src/components/unified-360.tsx'), 'utf8');
  const cssSrc = readFileSync(resolve(import.meta.dirname, '../src/app/globals.css'), 'utf8');
  const routeSrc = readFileSync(resolve(import.meta.dirname, '../src/app/api/research/[...workspace]/route.ts'), 'utf8');
  const ps1Src = readFileSync(resolve(import.meta.dirname, '../../scripts/start-workspace.ps1'), 'utf8');
  const backendSrc = readFileSync(resolve(import.meta.dirname, '../../backend/app/core/research_workspace.py'), 'utf8');

  // SSR Cookie Theme & ZERO <script> tag inside layout.tsx (prevents React 19 locale-switch console error)
  assert.ok(!layoutSrc.includes('<script'), 'layout.tsx must contain ZERO <script> tags');
  assert.ok(layoutSrc.includes('cookies()'));
  assert.ok(layoutSrc.includes('hissiyat_theme'));
  assert.ok(layoutSrc.includes('data-theme={initialTheme}'));
  assert.ok(layoutSrc.includes('ThemeToggle'));
  assert.ok(toggleSrc.includes('hissiyat_theme'));
  assert.ok(toggleSrc.includes('hissiyat.theme'));
  assert.ok(toggleSrc.includes('samesite=lax'));

  // Methods page 2x2 symmetric grid + SVG architecture diagram
  assert.ok(methodsSrc.includes('methods-diagram-svg'));
  assert.ok(methodsSrc.includes('methods-pillar-grid'));

  // 4th tab inside 360° Topic Study
  assert.ok(u360Src.includes('u360-tab-geo'));
  assert.ok(u360Src.includes('RunGlobalAttentionPanel'));

  // CSS Dark/Light tokens + forced black-on-white @media print
  assert.ok(cssSrc.includes('[data-theme="dark"]'));
  assert.ok(cssSrc.includes('[data-theme="light"]'));
  assert.ok(cssSrc.includes('@media print'));
  assert.ok(cssSrc.includes('--obs-canvas: #090C12'));
  assert.ok(cssSrc.includes('--obs-canvas: #F7F8FA'));

  // Protocol v12 synced everywhere + geo-map proxy routes + honest ECONNREFUSED vs timeout classification
  assert.ok(ps1Src.includes("protocol = 'research-workspace-v12'"));
  assert.ok(routeSrc.includes("workspaceProtocol = 'research-workspace-v12'"));
  assert.ok(routeSrc.includes('geo-map'));
  assert.ok(routeSrc.includes('ECONNREFUSED'));
  assert.ok(routeSrc.includes('upstream_timeout'));
  assert.ok(routeSrc.includes('upstream_error'));
  assert.ok(backendSrc.includes('WORKSPACE_PROTOCOL = "research-workspace-v12"'));
});

test('Frontend error mapper distinguishes ECONNREFUSED from HTTP 502/504 and AbortSignal timeouts in TR and EN', () => {
  assert.equal(mapHttpFailureCode(504, undefined), 'upstream_timeout');
  assert.equal(mapHttpFailureCode(502, undefined), 'upstream_error');
  assert.equal(mapHttpFailureCode(503, 'backend_unavailable'), 'backend_unavailable');
  assert.equal(mapHttpFailureCode(504, 'upstream_timeout'), 'upstream_timeout');

  assert.equal(mapFetchExceptionCode({name: 'TimeoutError'}), 'upstream_timeout');
  assert.equal(mapFetchExceptionCode({name: 'AbortError'}), 'upstream_timeout');
  assert.equal(mapFetchExceptionCode({name: 'TypeError', cause: {code: 'ECONNREFUSED'}}), 'backend_unavailable');

  // Localized TR & EN messages must never conflate timeout/upstream_error with backend_unavailable
  assert.notEqual(
    workspaceMessage(workspaceCopy.en, 'upstream_timeout'),
    workspaceMessage(workspaceCopy.en, 'backend_unavailable'),
  );
  assert.notEqual(
    workspaceMessage(workspaceCopy.en, 'upstream_error'),
    workspaceMessage(workspaceCopy.en, 'backend_unavailable'),
  );
  assert.notEqual(
    workspaceMessage(workspaceCopy.tr, 'upstream_timeout'),
    workspaceMessage(workspaceCopy.tr, 'backend_unavailable'),
  );
  assert.notEqual(
    workspaceMessage(workspaceCopy.tr, 'upstream_error'),
    workspaceMessage(workspaceCopy.tr, 'backend_unavailable'),
  );
});

test('Tab 4 GeoMapLoader survives React 19 StrictMode double-mount, never self-aborts on loading, enforces 28s timeout, falls back on 404, and recovers on Retry', async () => {
  assert.equal(GEO_MAP_CLIENT_TIMEOUT_MS, 28000);
  const wmapSrc = readFileSync(resolve(import.meta.dirname, '../src/components/world-map.tsx'), 'utf8');
  assert.ok(wmapSrc.includes('data-testid="geo-map-retry"'));
  assert.ok(wmapSrc.includes('}, [active, runId, retryCount]);'), 'useEffect must NOT depend on loading or data');

  const fakeGeoResponse = {
    topic: 'COP31',
    base_edition: 'en',
    start: '2026-10-30',
    end: '2026-11-28',
    default_layer: 'wikipedia',
    wikipedia: {status: 'ok', editions_discovered: 3, editions_active: 3, total_views: 5000, items: [], country_map: {}, note_tr: '', note_en: '', spread: {index: 70, label: 'global', top3_share_percent: 100}},
    trends: {status: 'not_configured', countries_queried: 0, countries_active: 0, items: [], country_map: {}, note_tr: '', note_en: '', spread: {index: 0, label: 'unavailable', top3_share_percent: 0}},
    insights: {spread: {index: 70, label: 'global', top3_share_percent: 100}, top_region: null, cross_layer_contrast: null},
    collected_at: '2026-12-01T12:00:00Z',
    cached: false,
  };

  // (a) React 19 StrictMode simulation: Mount 1 starts -> Cleanup 1 aborts -> Mount 2 starts immediately
  const strictLoader = createGeoMapLoader();
  const states1 = [];
  let callCount = 0;
  const strictRequester = (_path, {signal}) => new Promise((resolveReq, rejectReq) => {
    const thisCall = ++callCount;
    if (signal?.aborted) {
      rejectReq(Object.assign(new Error('AbortError'), {name: 'AbortError'}));
      return;
    }
    signal?.addEventListener('abort', () => {
      rejectReq(Object.assign(new Error('AbortError'), {name: 'AbortError'}));
    }, {once: true});
    setTimeout(() => {
      if (!signal?.aborted) resolveReq({...fakeGeoResponse, cached: thisCall === 2});
    }, 15);
  });

  const cleanup1 = strictLoader.start({
    runId: 'a'.repeat(32),
    requester: strictRequester,
    onState: s => states1.push(s),
  });
  // StrictMode immediate unmount + remount
  cleanup1();
  const cleanup2 = strictLoader.start({
    runId: 'a'.repeat(32),
    requester: strictRequester,
    onState: s => states1.push(s),
  });

  await new Promise(r => setTimeout(r, 45));
  assert.equal(callCount, 2);
  assert.equal(strictLoader.getState().status, 'success');
  assert.equal(strictLoader.getState().data?.cached, true);
  cleanup2();

  // (b) Timeout enforcement + 1-click Retry recovery (never stuck on loading!)
  const retryLoader = createGeoMapLoader();
  let shouldHang = true;
  const flakyRequester = (_path, {signal}) => new Promise((resolveReq, rejectReq) => {
    signal?.addEventListener('abort', () => {
      rejectReq(Object.assign(new Error('AbortError'), {name: 'AbortError'}));
    }, {once: true});
    if (!shouldHang) {
      setTimeout(() => resolveReq(fakeGeoResponse), 10);
    }
  });

  retryLoader.start({
    runId: 'b'.repeat(32),
    requester: flakyRequester,
    timeoutMs: 35,
    onState: () => {},
  });
  await new Promise(r => setTimeout(r, 70));
  assert.equal(retryLoader.getState().status, 'error');
  assert.equal(retryLoader.getState().error, 'upstream_timeout');

  // Now simulate clicking "Tekrar Dene / Retry"
  shouldHang = false;
  retryLoader.reset();
  retryLoader.start({
    runId: 'b'.repeat(32),
    requester: flakyRequester,
    timeoutMs: 500,
    onState: () => {},
  });
  await new Promise(r => setTimeout(r, 40));
  assert.equal(retryLoader.getState().status, 'success');
  assert.equal(retryLoader.getState().data?.topic, 'COP31');

  // (c) Seamless fallback from POST runs/{id}/geo-map 404 (expired RAM session) to standalone POST geo-map
  const fallbackLoader = createGeoMapLoader();
  const visitedPaths = [];
  fallbackLoader.start({
    runId: 'c'.repeat(32),
    fallback: {topic: 'COP31', wiki_article: 'COP31', language: 'en', start: '2026-10-30', end: '2026-11-28'},
    requester: async (path, opts) => {
      visitedPaths.push({path, data: opts.data});
      if (path.startsWith('runs/')) throw new Error('not_found');
      return fakeGeoResponse;
    },
    onState: () => {},
  });
  await new Promise(r => setTimeout(r, 25));
  assert.equal(fallbackLoader.getState().status, 'success');
  assert.deepEqual(visitedPaths.map(v => v.path), [`runs/${'c'.repeat(32)}/geo-map`, 'geo-map']);
  assert.equal(visitedPaths[1].data.topic, 'COP31');
  assert.equal(visitedPaths[1].data.window, 'custom');
});
