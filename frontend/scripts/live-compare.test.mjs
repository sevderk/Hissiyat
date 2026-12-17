import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';

import {CASE_CATEGORIES, CASE_GALLERY, QUICK_PICK_TOPICS, caseLive360Href} from '../src/lib/case-gallery.ts';
import {
  COMPARE_SLOT_COLORS,
  compareLiveHref,
  comparePresetChips,
  liveCompareCopy,
  parseCompareTopicsParam,
} from '../src/lib/live-compare.ts';
import {buildJsonExport, buildMarkdownBriefing} from '../src/lib/research-export.ts';

test('12-case gallery enforces multi-domain diversity, 3-way AI showcase, and Turkish Bitcoin vs. Altın localization', () => {
  assert.equal(CASE_GALLERY.length, 12);
  assert.equal(CASE_CATEGORIES.length, 7);

  const singles = CASE_GALLERY.filter(c => c.mode === 'unified_360');
  const compares = CASE_GALLERY.filter(c => c.mode === 'compare');
  assert.equal(singles.length, 6);
  assert.equal(compares.length, 6);

  // Home showcase (first 4 cards) must cover 4 distinct domains with ZERO Formula 1!
  const home4 = CASE_GALLERY.slice(0, 4);
  assert.equal(new Set(home4.map(c => c.category)).size, 4);
  for (const item of home4) {
    const joined = `${item.id} ${item.title.tr} ${item.title.en} ${item.tags.en.join(' ')}`.toLowerCase();
    assert.ok(!joined.includes('formula 1') && !joined.includes('hamilton') && !joined.includes('antonelli') && !joined.includes('verstappen'),
      `F1 topic must not appear in Home 4 showcase: ${item.id}`);
  }
  assert.deepEqual(home4.map(c => c.id), ['cop31-antalya', 'gta-vi-launch', 'chatgpt-gemini-claude', 'bitcoin-vs-gold']);

  // Card #3 showcases 3-way comparison out of the box!
  const ai3 = CASE_GALLERY.find(c => c.id === 'chatgpt-gemini-claude');
  assert.ok(ai3);
  const ai3Href = caseLive360Href(ai3, 'tr');
  const ai3Qs = new URLSearchParams(ai3Href.split('?')[1]);
  assert.equal(ai3Qs.get('preset'), 'compare');
  assert.deepEqual(parseCompareTopicsParam(ai3Qs.get('topics')), ['ChatGPT', 'Gemini', 'Claude']);

  // Card #4 is cleanly localized: TR -> Bitcoin vs. Altın (lang=tr, geo=TR), EN -> Bitcoin vs. Gold (lang=en, geo=worldwide)
  const btcCard = CASE_GALLERY.find(c => c.id === 'bitcoin-vs-gold');
  assert.ok(btcCard);
  assert.equal(btcCard.title.tr, 'Bitcoin vs. Altın');
  assert.equal(btcCard.title.en, 'Bitcoin vs. Gold');
  const trBtcQs = new URLSearchParams(caseLive360Href(btcCard, 'tr').split('?')[1]);
  assert.equal(trBtcQs.get('topicA'), 'Bitcoin');
  assert.equal(trBtcQs.get('topicB'), 'Altın');
  assert.equal(trBtcQs.get('lang'), 'tr');
  assert.equal(trBtcQs.get('geo'), 'TR');
  const enBtcQs = new URLSearchParams(caseLive360Href(btcCard, 'en').split('?')[1]);
  assert.equal(enBtcQs.get('topicA'), 'Bitcoin');
  assert.equal(enBtcQs.get('topicB'), 'Gold');
  assert.equal(enBtcQs.get('lang'), 'en');
  assert.equal(enBtcQs.get('geo'), 'worldwide');

  // Localized preset chips include 3-way AI Assistants, 4-way Coding Agents, and TR Bitcoin vs. Altın
  const trChips = comparePresetChips('tr');
  const enChips = comparePresetChips('en');
  assert.equal(trChips.length, 4);
  assert.equal(enChips.length, 4);
  assert.deepEqual(trChips[0].topics, ['ChatGPT', 'Gemini', 'Claude']);
  assert.deepEqual(trChips[0].wiki_articles, ['ChatGPT', 'Google Gemini', 'Claude (AI)']);
  assert.deepEqual(trChips[1].topics, ['Cursor', 'Antigravity', 'Codex', 'Claude Code']);
  assert.deepEqual(trChips[1].wiki_articles, ['Cursor (company)', 'Google Antigravity', 'OpenAI Codex', 'Claude Code']);
  assert.equal(trChips[2].label, 'Bitcoin vs. Altın');

  // Verify live-compare excerpt cards use properly styled flex-gap pills (never glued raw spans)
  const cmpSrc = readFileSync(resolve(import.meta.dirname, '../src/components/live-compare.tsx'), 'utf8');
  assert.ok(cmpSrc.includes('className="discourse-excerpt-meta"'));
  assert.ok(cmpSrc.includes('className="discourse-source-tag"'));
  assert.ok(cmpSrc.includes('className="discourse-excerpt-date"'));
  assert.ok(cmpSrc.includes('className={`hissiyat-pill is-${dim}`}'));
  assert.ok(!cmpSrc.includes('discourse-excerpt-head'));
  assert.deepEqual(trChips[2].topics, ['Bitcoin', 'Altın']);
  assert.equal(trChips[2].language, 'tr');
  assert.equal(enChips[2].label, 'Bitcoin vs. Gold');
  assert.deepEqual(enChips[2].topics, ['Bitcoin', 'Gold']);
  assert.equal(enChips[2].language, 'en');

  // 4-color palette tokens match spec
  assert.deepEqual(COMPARE_SLOT_COLORS, {A: '#0ea5e9', B: '#f59e0b', C: '#8b5cf6', D: '#10b981'});

  // Quick-pick topic chips & URL builders
  assert.ok(QUICK_PICK_TOPICS.tr.includes('COP31') && QUICK_PICK_TOPICS.tr.includes('Altın'));
  assert.ok(QUICK_PICK_TOPICS.en.includes('GTA VI') && QUICK_PICK_TOPICS.en.includes('EU AI Act'));
  assert.ok(compareLiveHref({topics: ['ChatGPT', 'Gemini', 'Claude']}).includes('topics=ChatGPT%2CGemini%2CClaude'));
  assert.deepEqual(Object.keys(liveCompareCopy.tr).sort(), Object.keys(liveCompareCopy.en).sort());
});

test('3-way compare_live Markdown & JSON exports include all 3 topics and strip raw excerpts & secrets', () => {
  const sampleRun = {
    id: 'a'.repeat(32),
    draft_id: 'b'.repeat(32),
    version: 1,
    source: 'compare_live',
    status: 'completed',
    created_at: '2026-12-07T12:00:00Z',
    expires_at: '2026-12-08T12:00:00Z',
    scope: {
      source: 'compare_live',
      topics: ['ChatGPT', 'Gemini', 'Claude'],
      topic_a: 'ChatGPT',
      topic_b: 'Gemini',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
      discourse_sources: ['bluesky', 'hackernews'],
    },
    result: {
      kind: 'compare_live',
      data: {
        topics: ['ChatGPT', 'Gemini', 'Claude'],
        topic_a: 'ChatGPT',
        topic_b: 'Gemini',
        language: 'en',
        geo: 'worldwide',
        window: '30d',
        start: '2026-11-05',
        end: '2026-12-05',
        run_id_a: '1'.repeat(32),
        run_id_b: '2'.repeat(32),
        sides: [
          {
            slot: 'A',
            topic: 'ChatGPT',
            child_run_id: '1'.repeat(32),
            kpi: {
              topic: 'ChatGPT',
              wiki_peak: {value: 95000, date: '2026-11-18', title: 'ChatGPT', total: 1400000},
              trends_peak: {value: 100, date: '2026-11-18', term: 'ChatGPT', cadence: 'daily'},
              wiki_edits: {total_edits: 42, active_days: 12, peak_day: '2026-11-18', peak_edits: 9, peak_ratio: 2.5},
              merged_anomaly_dates: 3,
              anomaly_count: 4,
              peak_lag: null,
              discourse_sample: 20,
            },
            excerpts: [{id: 'P1', excerpt: 'SECRET_SIDE_A_POST @handle_a AIzaSyFakeKey1234567890'}],
          },
          {
            slot: 'B',
            topic: 'Gemini',
            child_run_id: '2'.repeat(32),
            kpi: {
              topic: 'Gemini',
              wiki_peak: {value: 62000, date: '2026-11-19', title: 'Gemini', total: 910000},
              trends_peak: {value: 74, date: '2026-11-19', term: 'Gemini', cadence: 'daily'},
              wiki_edits: {total_edits: 31, active_days: 10, peak_day: '2026-11-19', peak_edits: 7, peak_ratio: 2.1},
              merged_anomaly_dates: 2,
              anomaly_count: 3,
              peak_lag: null,
              discourse_sample: 18,
            },
            excerpts: [{id: 'P1', excerpt: 'SECRET_SIDE_B_POST @handle_b'}],
          },
          {
            slot: 'C',
            topic: 'Claude',
            child_run_id: '3'.repeat(32),
            kpi: {
              topic: 'Claude',
              wiki_peak: {value: 41000, date: '2026-11-20', title: 'Claude', total: 620000},
              trends_peak: {value: 68, date: '2026-11-20', term: 'Claude', cadence: 'daily'},
              wiki_edits: {total_edits: 28, active_days: 9, peak_day: '2026-11-20', peak_edits: 6, peak_ratio: 2.0},
              merged_anomaly_dates: 2,
              anomaly_count: 3,
              peak_lag: null,
              discourse_sample: 22,
            },
            excerpts: [{id: 'P1', excerpt: 'SECRET_SIDE_C_POST @handle_c'}],
          },
        ],
        side_a: {discourse: {excerpts: [{id: 'P1', excerpt: 'SECRET_SIDE_A_POST'}]}},
        side_b: {discourse: {excerpts: [{id: 'P1', excerpt: 'SECRET_SIDE_B_POST'}]}},
        aligned_series: {slots: ['A', 'B', 'C'], trends: [], wiki: [], trends_cadence: 'daily', trends_days: 0, wiki_days: 0},
        hissiyat_diff: [
          {
            id: 'positive_support',
            by_slot: {A: {pct: 40, count: 8}, B: {pct: 50, count: 9}, C: {pct: 64, count: 14}},
            leader_slot: 'C',
            spread: 24,
            pct_a: 40, count_a: 8, pct_b: 50, count_b: 9, delta_pct: -10, leader: 'b',
          },
        ],
        theme_diff: {
          shared_themes: [{term: 'coding', slots: ['A', 'B', 'C'], support_a: 8, support_b: 7}],
          unique_by_slot: {
            A: [{term: 'openai', support: 9}],
            B: [{term: 'deepmind', support: 8}],
            C: [{term: 'anthropic', support: 10}],
          },
          unique_a_themes: [{term: 'openai', support: 9}],
          unique_b_themes: [{term: 'deepmind', support: 8}],
        },
        kpi_matrix: {
          a: {topic: 'ChatGPT', wiki_peak: null, trends_peak: null, wiki_edits: null, merged_anomaly_dates: 3, anomaly_count: 4, peak_lag: null, discourse_sample: 20},
          b: {topic: 'Gemini', wiki_peak: null, trends_peak: null, wiki_edits: null, merged_anomaly_dates: 2, anomaly_count: 3, peak_lag: null, discourse_sample: 18},
          leaders: {wiki_total: 'a', trends_peak: 'a', wiki_total_slot: 'A', trends_peak_slot: 'A'},
        },
        collected_at: '2026-12-07T12:00:00Z',
      },
    },
  };

  const md = buildMarkdownBriefing(sampleRun, 'en');
  assert.ok(md.includes('ChatGPT vs. Gemini vs. Claude'));
  assert.ok(md.includes('Side-by-Side KPI Matrix'));
  assert.ok(md.includes('4-Dimension Hissiyat Face-Off'));
  assert.ok(md.includes('Shared vs. Unique Themes'));
  assert.ok(md.includes('coding (A·B·C)'));
  assert.ok(md.includes('openai') && md.includes('deepmind') && md.includes('anthropic'));
  assert.ok(!md.includes('SECRET_SIDE_A_POST') && !md.includes('SECRET_SIDE_B_POST') && !md.includes('SECRET_SIDE_C_POST'));
  assert.ok(!md.includes('@handle_a') && !md.includes('@handle_c') && !md.includes('AIzaSyFakeKey'));

  const jsonStr = buildJsonExport(sampleRun);
  assert.ok(!jsonStr.includes('SECRET_SIDE_A_POST'));
  assert.ok(!jsonStr.includes('SECRET_SIDE_B_POST'));
  assert.ok(!jsonStr.includes('SECRET_SIDE_C_POST'));
  assert.ok(!jsonStr.includes('@handle_a'));
  assert.ok(!jsonStr.includes('AIzaSyFakeKey'));
});

test('Next.js proxy forwards Set-Cookie for runs/compare-live and keeps protocol research-workspace-v17 synced', () => {
  const ps1 = readFileSync(resolve(import.meta.dirname, '../../scripts/start-workspace.ps1'), 'utf8');
  const nextConfig = readFileSync(resolve(import.meta.dirname, '../next.config.ts'), 'utf8');
  const route = readFileSync(resolve(import.meta.dirname, '../src/app/api/research/[...workspace]/route.ts'), 'utf8');
  const backend = readFileSync(resolve(import.meta.dirname, '../../backend/app/core/research_workspace.py'), 'utf8');

  assert.ok(ps1.includes("protocol = 'research-workspace-v17'"));
  assert.ok(ps1.includes('Remove-Item -LiteralPath $workspaceDistDir -Recurse -Force'));
  assert.ok(ps1.includes('[switch]$RestartWeb'));
  assert.ok(nextConfig.includes('turbopackFileSystemCacheForDev: false'));
  assert.ok(route.includes("workspaceProtocol = 'research-workspace-v17'"));
  assert.ok(route.includes("const sessionCreatePaths = new Set(['drafts', 'runs/unified-360', 'runs/text-lab', 'runs/compare-live'])"));
  assert.ok(route.includes('sessionCreatePaths.has(path)'));
  assert.ok(route.includes('compare-brief'));
  assert.ok(route.includes('125000'));
  assert.ok(backend.includes('WORKSPACE_PROTOCOL = "research-workspace-v17"'));
});
