import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';

import {
  FLOW_CHART_VIEWBOX,
  FLOW_DIMENSION_META,
  TEXT_LAB_SAMPLES,
  buildFlowChartColumns,
  textLabCopy,
} from '../src/lib/text-lab.ts';
import {buildJsonExport, buildMarkdownBriefing, exportFilename} from '../src/lib/research-export.ts';

const sampleTextLabRun = {
  id: 'a1b2c3d4e5f60718293a4b5c6d7e8f90',
  draft_id: '00000000000000000000000000000000',
  version: 1,
  source: 'text_lab',
  status: 'completed',
  created_at: '2026-11-28T14:20:00+00:00',
  expires_at: '2026-11-29T14:20:00+00:00',
  scope: {
    source: 'text_lab',
    title: 'Elektrikli Ulaşım Raporu',
    language: 'tr',
    segmentation: 'article',
    input_mode: 'pdf',
    nlp_engine: 'lexical_v1',
  },
  result: {
    kind: 'text_lab',
    data: {
      title: 'Elektrikli Ulaşım Raporu',
      input_mode: 'pdf',
      segmentation: 'article',
      language: 'tr',
      language_auto_detected: true,
      csv_column: null,
      truncated: false,
      nlp_engine: 'lexical_v1',
      gpu_accelerated: false,
      model_label_tr: 'Sözlük Tabanlı Hissiyat v1 (CPU)',
      model_label_en: 'Lexical Hissiyat v1 (CPU)',
      segment_count: 6,
      word_count: 240,
      estimated_reading_minutes: 1.2,
      signal_density_pct: 83.3,
      dominant_dimension: {id: 'concern_critique', count: 2, share_percent: 33.3},
      hissiyat_profile: {
        total_analyzed: 6,
        multi_label: true,
        unclassified_count: 1,
        neutral_informational_count: 1,
        neutral_informational_percent: 16.7,
        dimensions: [
          {id: 'need_question', count: 1, share_percent: 16.7},
          {id: 'positive_support', count: 1, share_percent: 16.7},
          {id: 'concern_critique', count: 2, share_percent: 33.3},
          {id: 'experience', count: 1, share_percent: 16.7},
        ],
      },
      flow_bins: [
        {
          bin_index: 1,
          label_tr: 'Bölüm 1',
          label_en: 'Section 1',
          start_pct: 0,
          end_pct: 50,
          segment_count: 3,
          signal_density_pct: 100,
          counts: {experience: 1, need_question: 0, concern_critique: 1, positive_support: 1, neutral_informational: 0},
          shares: {experience: 33.3, need_question: 0, concern_critique: 33.3, positive_support: 33.4, neutral_informational: 0},
        },
        {
          bin_index: 2,
          label_tr: 'Bölüm 2',
          label_en: 'Section 2',
          start_pct: 50,
          end_pct: 100,
          segment_count: 3,
          signal_density_pct: 66.7,
          counts: {experience: 0, need_question: 1, concern_critique: 1, positive_support: 0, neutral_informational: 1},
          shares: {experience: 0, need_question: 33.3, concern_critique: 33.3, positive_support: 0, neutral_informational: 33.4},
        },
      ],
      theme_method: 'tfidf_nmf_bilingual_v1',
      themes: [
        {id: 'theme-1', label: 'elektrikli · otobüs · şarj', size: 4, share_percent: 66.7, keywords: ['elektrikli', 'otobüs', 'şarj']},
      ],
      top_keywords: [
        {term: 'şarj', doc_count: 4},
        {term: 'otobüs', doc_count: 3},
      ],
      segments: [
        {
          id: 'S1',
          index: 1,
          pos_pct: 0,
          dimensions: ['experience'],
          text: 'RAW_UPLOADED_PARAGRAPH_SECRET @leakhandle must never appear in exported briefings',
        },
      ],
      excerpts_stripped_on_save: false,
      caveat: 'Bu analiz yalnızca yüklenen belgeyle sınırlıdır.',
      collected_at: '2026-11-28T14:20:00+00:00',
    },
  },
};

test('TEXT_LAB_SAMPLES and textLabCopy maintain full TR/EN parity', () => {
  assert.equal(TEXT_LAB_SAMPLES.length, 2);
  const trSample = TEXT_LAB_SAMPLES.find(s => s.id === 'tr_article');
  const enSample = TEXT_LAB_SAMPLES.find(s => s.id === 'en_corpus');
  assert.ok(trSample && trSample.text.split('\n\n').length >= 6);
  assert.ok(enSample && enSample.text.split('\n').length >= 10);

  const trKeys = Object.keys(textLabCopy.tr).sort();
  const enKeys = Object.keys(textLabCopy.en).sort();
  assert.deepEqual(trKeys, enKeys);
  assert.equal(FLOW_DIMENSION_META.length, 5);
});

test('buildFlowChartColumns produces valid bounded SVG geometry', () => {
  const cols = buildFlowChartColumns(sampleTextLabRun.result.data.flow_bins);
  assert.equal(cols.length, 2);
  for (const col of cols) {
    assert.ok(col.x >= FLOW_CHART_VIEWBOX.padLeft);
    assert.ok(col.x + col.width <= FLOW_CHART_VIEWBOX.width - FLOW_CHART_VIEWBOX.padRight + 0.01);
    assert.ok(col.width >= 18);
    assert.equal(col.stacks.length, 5);
    for (const st of col.stacks) {
      assert.ok(st.height >= 0);
      assert.ok(st.y >= FLOW_CHART_VIEWBOX.padTop - 0.5);
      assert.ok(st.y + st.height <= FLOW_CHART_VIEWBOX.height - FLOW_CHART_VIEWBOX.padBottom + 0.5);
    }
  }
  assert.deepEqual(buildFlowChartColumns([]), []);
});

test('Markdown and JSON exports for text_lab include flow/themes/AI brief and strip ZERO raw segments/PII', () => {
  const aiBrief = {
    mode: 'discourse_brief',
    language: 'tr',
    sample_size: 6,
    sources_active: ['pdf'],
    ai_status: 'verified',
    model_used: 'gemini-2.5-flash',
    ai_error: null,
    brief: {
      headline: 'Elektrikli otobüs dönüşümünde destek ile şarj endişesi dengeleniyor',
      summary: 'Metin ilk bölümlerde sessiz sürüş memnuniyetini öne çıkarırken ilerleyen bölümlerde şarj altyapısı ve bakım bütçesi kaygılarına odaklanıyor.',
      dominant_themes: ['Şarj altyapısı ve yoğun saat gecikmeleri', 'Temiz ulaşım desteği'],
      caveat: 'Yalnızca yüklenen 6 segmentlik belgeyi yansıtır.',
    },
  };

  const md = buildMarkdownBriefing(sampleTextLabRun, 'tr', {discourseBrief: aiBrief});
  assert.ok(md.includes('Elektrikli Ulaşım Raporu'));
  assert.ok(md.includes('Metin & Makale Laboratuvarı'));
  assert.ok(md.includes('Metin Boyunca Hissiyat Akışı'));
  assert.ok(md.includes('Bölüm 1'));
  assert.ok(md.includes('Bölüm 2'));
  assert.ok(md.includes('Sözlük Tabanlı Hissiyat v1 (CPU)'));
  assert.ok(md.includes('AI Metin & Makale Sentezi (Gemini)'));
  assert.ok(md.includes('Elektrikli otobüs dönüşümünde destek ile şarj endişesi dengeleniyor'));
  assert.ok(!md.includes('RAW_UPLOADED_PARAGRAPH_SECRET'));
  assert.ok(!md.includes('@leakhandle'));

  const jsonStr = buildJsonExport(sampleTextLabRun, {discourseBrief: aiBrief});
  assert.ok(!jsonStr.includes('RAW_UPLOADED_PARAGRAPH_SECRET'));
  assert.ok(!jsonStr.includes('@leakhandle'));
  const parsed = JSON.parse(jsonStr);
  assert.deepEqual(parsed.run.result.data.segments, []);
  assert.equal(parsed.run.result.data.excerpts_stripped_for_export, true);
  assert.equal(exportFilename(sampleTextLabRun, 'md'), 'hissiyat-elektrikli-ulasim-raporu-2026-11-28.md');
});

test('M7 protocol v13, 7.3 MB upload proxy route, print segment exclusion, and CSS balance are intact', () => {
  const ps1 = readFileSync(resolve(import.meta.dirname, '../../scripts/start-workspace.ps1'), 'utf8');
  const route = readFileSync(resolve(import.meta.dirname, '../src/app/api/research/[...workspace]/route.ts'), 'utf8');
  const backend = readFileSync(resolve(import.meta.dirname, '../../backend/app/core/research_workspace.py'), 'utf8');
  const css = readFileSync(resolve(import.meta.dirname, '../src/app/globals.css'), 'utf8');
  const trMsg = JSON.parse(readFileSync(resolve(import.meta.dirname, '../messages/workspace-tr.json'), 'utf8'));
  const enMsg = JSON.parse(readFileSync(resolve(import.meta.dirname, '../messages/workspace-en.json'), 'utf8'));

  assert.ok(ps1.includes("protocol = 'research-workspace-v13'"));
  assert.ok(route.includes("workspaceProtocol = 'research-workspace-v13'"));
  assert.ok(backend.includes('WORKSPACE_PROTOCOL = "research-workspace-v13"'));
  assert.ok(route.includes('runs/text-lab'));
  assert.ok(route.includes('text-brief'));
  assert.ok(route.includes('7_300_000'));
  assert.ok(css.includes('#tlab-panel-segments'));
  assert.ok(css.includes('#text-lab-paste') && css.includes('min-height: 220px') && css.includes('font-weight: 400'));
  assert.equal((css.match(/\{/g) || []).length, (css.match(/\}/g) || []).length);

  for (const code of [
    'text_lab_empty_input',
    'text_lab_too_short',
    'text_lab_unsupported_format',
    'text_lab_pdf_encrypted',
    'text_lab_pdf_no_text',
    'text_lab_csv_column_not_found',
  ]) {
    assert.ok(typeof trMsg.errors[code] === 'string' && trMsg.errors[code].length > 5, `missing tr error: ${code}`);
    assert.ok(typeof enMsg.errors[code] === 'string' && enMsg.errors[code].length > 5, `missing en error: ${code}`);
  }
});
