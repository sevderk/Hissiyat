import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';

import {
  buildJsonExport,
  buildMarkdownBriefing,
  exportFilename,
  sanitizeRunForExport,
  scrubExportText,
} from '../src/lib/research-export.ts';

function sampleUnifiedRun() {
  return {
    id: 'a1b2c3d4e5f60718293a4b5c6d7e8f90',
    draft_id: '11111111111111111111111111111111',
    version: 1,
    source: 'unified_360',
    status: 'completed',
    created_at: '2026-11-26T12:00:00+00:00',
    saved_at: '2026-11-26T12:05:00+00:00',
    expires_at: '2026-12-26T12:05:00+00:00',
    meta: {
      custom_title: 'İstanbul Şampiyonluk ve Gündem 360°',
      note: 'Tez incelemesi — @gizli_kullanici bahsi temizlenmeli',
      tags: ['istanbul', 'şampiyonluk'],
      pinned: true,
    },
    scope: {
      source: 'unified_360',
      topic: 'İstanbul',
      language: 'tr',
      geo: 'TR',
      window: '30d',
      start: '2026-10-25',
      end: '2026-11-23',
      discourse_sources: ['bluesky', 'mastodon'],
    },
    result: {
      kind: 'unified_360',
      data: {
        topic: 'İstanbul',
        language: 'tr',
        geo: 'TR',
        window: '30d',
        start: '2026-10-25',
        end: '2026-11-23',
        wiki_auto_resolved: true,
        sub_status: {
          wiki: {status: 'ok', error: null},
          trends: {status: 'ok', error: null},
          discourse: {status: 'ok', error: null},
        },
        wiki: {
          title: 'İstanbul',
          edition: 'tr',
          start: '2026-10-25',
          end: '2026-11-23',
          article_url: 'https://tr.wikipedia.org/wiki/%C4%B0stanbul',
          points: [{date: '2026-11-02', value: 14500, status: 'observed'}],
          summary: {total: 120000, observed_days: 30, missing_days: 0, peak_views: 14500, peak_day: '2026-11-02', peak_ties: 1},
          edit_activity: {
            total_edits: 24, active_days: 9, peak_day: '2026-11-02', peak_edits: 8,
            mean_daily_edits: 0.8, peak_ratio: 10.0, truncated: false, daily: [],
          },
        },
        trends: {
          source: 'google_trends_research',
          measurement: 'consistently_scaled_search_interest',
          term: 'İstanbul',
          requested_geography: 'TR',
          geography_label_basis: 'requested_region',
          cadence: 'daily',
          cached: false,
          points: [{date: '2026-11-01', value: 94, status: 'observed'}],
          summary: {
            geography: 'TR', cadence: 'daily', first_period: '2026-10-25', last_period: '2026-11-23',
            direction: 'increased', nonzero: 30, ambiguous_zero: 0, missing: 0, suppressed: 0,
            peak_period: '2026-11-01', peak_value: 94, peak_ties: 1,
          },
        },
        paired_days: 30,
        direction: 'same',
        directions: ['rising', 'rising'],
        summaries: [],
        trends_ambiguous_zero: 0,
        anomalies: [{
          date: '2026-11-02', value: 14500, baseline: 3200, ratio: 4.53, z_score: 6.1,
          series_label: 'Wikipedia: İstanbul', kind: 'peak', is_sustained_plateau: false,
        }],
        divergences: [{
          date: '2026-11-01', leader: 'Google Trends: İstanbul', other: 'Wikipedia: İstanbul',
          leader_value: 94, other_value: 4000, leader_z: 4.1, other_z: 1.1, gap_z: 3.0,
        }],
        peak_lag: {
          first_series: 'Wikipedia: İstanbul',
          second_series: 'Google Trends: İstanbul',
          first_peak_date: '2026-11-02',
          second_peak_date: '2026-11-01',
          lag_days: 1,
          abs_lag_days: 1,
          lead_series: 'Google Trends: İstanbul',
        },
        discourse: {
          query: 'İstanbul',
          language: 'tr',
          sources_requested: ['bluesky', 'mastodon'],
          sources_active: ['bluesky', 'mastodon'],
          sample_size: 42,
          source_counts: {bluesky: 30, mastodon: 12},
          source_status: {bluesky: {status: 'ok', count: 30}, mastodon: {status: 'ok', count: 12}},
          hissiyat_profile: {
            total_analyzed: 42,
            multi_label: true,
            unclassified_count: 14,
            neutral_informational_count: 14,
            neutral_informational_percent: 33.3,
            dimensions: [
              {id: 'need_question', count: 8, share_percent: 19.0},
              {id: 'positive_support', count: 10, share_percent: 23.8},
              {id: 'concern_critique', count: 12, share_percent: 28.6},
              {id: 'experience', count: 6, share_percent: 14.3},
            ],
          },
          theme_method: 'nmf',
          themes: [
            {id: 'theme-1', label: 'ulaşım · metro · hava', size: 18, share_percent: 42.9, keywords: ['ulaşım', 'metro', 'hava']},
          ],
          top_keywords: [{term: 'metro', doc_count: 14}],
          excerpts: [
            {id: 'P1', source: 'bluesky', published_at: '2026-11-02T10:00:00Z',
              dimensions: ['concern_critique'], excerpt: 'RAW_USER_EXCERPT_MUST_NEVER_APPEAR_IN_EXPORT @realperson'},
          ],
          editorial_excerpts: [
            {id: 'E1', source: 'wikimedia_talk', published_at: '2026-11-02T11:00:00Z',
              dimensions: [], excerpt: 'RAW_TALK_EXCERPT_MUST_NEVER_APPEAR_IN_EXPORT'},
          ],
          excerpts_stripped_on_save: false,
          caveat: 'N=42 anonim örneklem.',
          collected_at: '2026-11-26T12:00:00Z',
        },
        kpis: {
          peak_attention: {
            wiki: {value: 14500, date: '2026-11-02', title: 'İstanbul', total: 120000},
            trends: {value: 94, date: '2026-11-01', term: 'İstanbul', cadence: 'daily'},
          },
          edit_bursts: {total_edits: 24, active_days: 9, peak_day: '2026-11-02', peak_edits: 8, peak_ratio: 10.0},
          peak_lag: {
            first_series: 'Wikipedia: İstanbul',
            second_series: 'Google Trends: İstanbul',
            first_peak_date: '2026-11-02',
            second_peak_date: '2026-11-01',
            lag_days: 1,
            abs_lag_days: 1,
            lead_series: 'Google Trends: İstanbul',
          },
          anomaly_count: 1,
          discourse_sample: 42,
          dominant_hissiyat: {id: 'concern_critique', count: 12, share_percent: 28.6},
        },
        resolved_at: '2026-11-26T12:00:00Z',
        collected_at: '2026-11-26T12:00:00Z',
      },
    },
  };
}

test('Markdown briefing includes Turkish Unicode, KPIs, verified AI sources, Hissiyat, and zero raw excerpts or handles', () => {
  const run = sampleUnifiedRun();
  const extras = {
    eventAnalyses: [{
      mode: 'explain_date',
      target_date: '2026-11-02',
      language: 'tr',
      ai_status: 'verified',
      model: 'gemini-2.5-flash',
      cached: false,
      evidence: [{
        id: 'E1',
        source_type: 'google_news',
        title: 'İstanbul metro hattında yeni düzenleme',
        publisher: 'NTV Haber',
        published_date: '2026-11-01',
        url: 'https://ntv.com.tr/istanbul-metro-duzenleme',
        snippet: 'Haber özeti',
        relevance_note: 'Spike window',
      }],
      analysis: {
        headline: '1 Kasım 2026 ulaşım duyurusu ilgiyi artırdı.',
        summary: 'Google Trends ilgisi 1 Kasım tarihinde zirve yaptı ve Wikipedia okuması 1 gün sonra takip etti.',
        hypotheses: [{
          claim: 'Yeni metro düzenlemesi aramaları tetikledi.',
          evidence_ids: ['E1'],
          relationship: 'possible_catalyst',
        }],
        divergence_or_lag_insight: 'Arama ilgisi 1 gün önden gitti.',
        uncertainty_note: 'Zaman örtüşmesi nedensellik kanıtlamaz.',
        follow_up_questions: [],
        abstained: false,
      },
    }],
    discourseBrief: {
      mode: 'discourse_brief',
      language: 'tr',
      sample_size: 42,
      sources_active: ['bluesky', 'mastodon'],
      ai_status: 'verified',
      model_used: 'gemini-2.5-flash',
      ai_error: null,
      brief: {
        headline: 'Söylem metro ve şehir içi ulaşım etrafında yoğunlaşıyor.',
        summary: 'Paylaşımlar günlük ulaşım deneyimleri ve yeni düzenlemeye dair soruları öne çıkarıyor.',
        dominant_themes: ['Metro hattı düzenlemesi', 'Günlük trafik deneyimleri'],
        caveat: 'N=42 paylaşım genel nüfusu temsil etmez.',
      },
    },
  };

  const md = buildMarkdownBriefing(run, 'tr', extras);
  assert.ok(md.includes('# İstanbul Şampiyonluk ve Gündem 360°'));
  assert.ok(md.includes('Wikipedia Düzenleme Hareketliliği'));
  assert.ok(md.includes('[İstanbul metro hattında yeni düzenleme](https://ntv.com.tr/istanbul-metro-duzenleme)'));
  assert.ok(md.includes('Endişe & Eleştiri'));
  assert.ok(md.includes('AI Söylem Özeti (Gemini)'));
  assert.ok(md.includes('Nedensellik sınırı'));
  // Strict zero-excerpt & zero-handle privacy guarantee
  assert.ok(!md.includes('RAW_USER_EXCERPT_MUST_NEVER_APPEAR_IN_EXPORT'));
  assert.ok(!md.includes('RAW_TALK_EXCERPT_MUST_NEVER_APPEAR_IN_EXPORT'));
  assert.ok(!md.includes('@gizli_kullanici'));
  assert.ok(!md.includes('@realperson'));
});

test('JSON export strips raw excerpts, handles, and secret-like strings cleanly', () => {
  const run = sampleUnifiedRun();
  run.api_key = 'AIzaSyFakeSecretKey1234567890';
  const rawJson = buildJsonExport(run);
  const parsed = JSON.parse(rawJson);

  assert.equal(parsed.export_format, 'hissiyat-briefing-v1');
  assert.deepEqual(parsed.run.result.data.discourse.excerpts, []);
  assert.deepEqual(parsed.run.result.data.discourse.editorial_excerpts, []);
  assert.equal(parsed.run.result.data.discourse.excerpts_stripped_for_export, true);
  assert.ok(!rawJson.includes('RAW_USER_EXCERPT_MUST_NEVER_APPEAR_IN_EXPORT'));
  assert.ok(!rawJson.includes('RAW_TALK_EXCERPT_MUST_NEVER_APPEAR_IN_EXPORT'));
  assert.ok(!rawJson.includes('AIzaSyFakeSecretKey1234567890'));
  assert.ok(!rawJson.includes('@gizli_kullanici'));

  const sanitized = sanitizeRunForExport(run);
  assert.equal('api_key' in sanitized, false);
});

test('exportFilename normalizes Turkish Unicode characters safely and scrubExportText redacts handles & keys', () => {
  const run = sampleUnifiedRun();
  assert.equal(exportFilename(run, 'md'), 'hissiyat-istanbul-sampiyonluk-ve-gundem-360-2026-11-26.md');
  assert.equal(exportFilename(run, 'json'), 'hissiyat-istanbul-sampiyonluk-ve-gundem-360-2026-11-26.json');
  assert.equal(scrubExportText('Merhaba @VikiYılmaz api_key=AIzaSyTestKey987654321'), 'Merhaba [redacted-handle] [redacted]');
});

test('protocol research-workspace-v11 is synced across launcher, backend, and Next.js proxy', () => {
  const ps1 = readFileSync(resolve(import.meta.dirname, '../../scripts/start-workspace.ps1'), 'utf8');
  const route = readFileSync(resolve(import.meta.dirname, '../src/app/api/research/[...workspace]/route.ts'), 'utf8');
  const backend = readFileSync(resolve(import.meta.dirname, '../../backend/app/core/research_workspace.py'), 'utf8');
  assert.ok(ps1.includes("protocol = 'research-workspace-v11'"));
  assert.ok(route.includes("workspaceProtocol = 'research-workspace-v11'"));
  assert.ok(backend.includes('WORKSPACE_PROTOCOL = "research-workspace-v11"'));
});
