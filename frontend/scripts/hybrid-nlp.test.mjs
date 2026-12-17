import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';

import {
  formatDurationCompact,
  formatEngineBadgeText,
  formatNeuralLiftText,
  formatProvenanceLabel,
  formatSimpleEnginePill,
  formatTechnicalDetailsText,
  isHybridGpuEngine,
  nlpCopy,
  shortGpuName,
  shortModelTag,
} from '../src/lib/nlp-telemetry.ts';
import {buildJsonExport, buildMarkdownBriefing} from '../src/lib/research-export.ts';

const gpuTelemetry = {
  engine: 'hybrid_gpu_v2',
  model_id: 'Qwen/Qwen2.5-3B-Instruct',
  quantization: '4bit-nf4',
  device: 'cuda:0 (NVIDIA GeForce RTX 3060 Laptop GPU)',
  gpu_accelerated: true,
  inference_ms: 4800,
  lexical_labeled_count: 4,
  neural_promoted_count: 9,
  lexical_vetoed_count: 2,
  excluded_neural_news: 3,
  fallback_reason: null,
};

const cpuTelemetry = {
  engine: 'lexical_v1',
  model_id: null,
  quantization: null,
  device: 'cpu',
  gpu_accelerated: false,
  inference_ms: 6,
  lexical_labeled_count: 4,
  neural_promoted_count: 0,
  lexical_vetoed_count: 0,
  excluded_neural_news: 0,
  fallback_reason: 'disabled_without_model',
};

test('plain-language NLP pills, collapsible technical details, and TR/EN copy parity', () => {
  assert.equal(isHybridGpuEngine('hybrid_gpu_v2'), true);
  assert.equal(isHybridGpuEngine('hybrid_gpu_v1'), true);
  assert.equal(isHybridGpuEngine('lexical_v1'), false);

  assert.equal(shortModelTag('Qwen/Qwen2.5-3B-Instruct'), 'Qwen2.5-3B');
  assert.equal(shortModelTag('Qwen/Qwen2.5-1.5B-Instruct'), 'Qwen2.5-1.5B');
  assert.equal(shortGpuName(gpuTelemetry.device), 'RTX 3060');
  assert.equal(formatDurationCompact(4800, 'tr'), '4.8 sn');
  assert.equal(formatDurationCompact(4800, 'en'), '4.8 s');
  assert.equal(formatDurationCompact(6, 'tr'), '6 ms');

  // Plain-language primary badges (zero decorative emojis)
  assert.equal(formatSimpleEnginePill(gpuTelemetry, 'tr'), 'Derin Yapay Zeka Analizi');
  assert.equal(formatSimpleEnginePill(gpuTelemetry, 'en'), 'Deep AI Analysis');
  assert.equal(formatSimpleEnginePill(cpuTelemetry, 'tr'), 'Hızlı Temel Analiz');
  assert.equal(formatSimpleEnginePill(cpuTelemetry, 'en'), 'Fast Basic Analysis');

  // Discreet collapsible technical details (for thesis jury)
  assert.equal(
    formatTechnicalDetailsText(gpuTelemetry, 'tr'),
    'Qwen2.5-3B · RTX 3060 · Sözlük: 4 · Yapay Zeka Katkısı: +9 · 2 düzeltme · 4.8 sn',
  );
  assert.equal(
    formatTechnicalDetailsText(gpuTelemetry, 'en'),
    'Qwen2.5-3B · RTX 3060 · Lexical: 4 · AI Lift: +9 · 2 vetoed · 4.8 s',
  );

  // Full technical strings retained for Markdown exports
  assert.equal(formatEngineBadgeText(gpuTelemetry, 'tr'), 'Hibrit GPU · Qwen2.5-3B (RTX 3060)');
  assert.equal(formatEngineBadgeText(gpuTelemetry, 'en'), 'Hybrid GPU · Qwen2.5-3B (RTX 3060)');
  assert.equal(
    formatNeuralLiftText(gpuTelemetry, 'tr'),
    'Sözlük: 4 · Yapay Zeka Katkısı: +9 segment · 2 düzeltme · 4800 ms',
  );

  // Clean everyday excerpt provenance pills
  assert.equal(formatProvenanceLabel('neural', 'tr'), 'Yapay Zeka');
  assert.equal(formatProvenanceLabel('hybrid', 'tr'), 'Birleşik');
  assert.equal(formatProvenanceLabel('lexical', 'tr'), 'Kural');
  assert.equal(formatProvenanceLabel('neutral', 'tr'), null);

  assert.equal(formatProvenanceLabel('neural', 'en'), 'AI');
  assert.equal(formatProvenanceLabel('hybrid', 'en'), 'Combined');
  assert.equal(formatProvenanceLabel('lexical', 'en'), 'Rule');

  assert.deepEqual(Object.keys(nlpCopy.tr).sort(), Object.keys(nlpCopy.en).sort());
  assert.deepEqual(Object.keys(nlpCopy.tr.fallbacks).sort(), Object.keys(nlpCopy.en.fallbacks).sort());
  assert.equal(nlpCopy.tr.selectorLabel, 'Analiz Derinliği');
  assert.equal(nlpCopy.en.selectorLabel, 'Analysis Depth');
  // Plain-language hint must not expose raw technical acronyms
  assert.ok(!/\b(?:NLI|NF4|CPU)\b/.test(nlpCopy.tr.gpuReadyHint));
  assert.ok(!/\b(?:NLI|NF4|CPU)\b/.test(nlpCopy.en.gpuReadyHint));
});

test('Markdown and JSON exports embed Qwen2.5 telemetry & filtering_funnel while stripping raw excerpts', () => {
  const discourseRun = {
    id: '11223344556677889900aabbccddeeff',
    draft_id: '00000000000000000000000000000000',
    version: 1,
    source: 'discourse',
    status: 'completed',
    created_at: '2026-12-03T14:00:00+00:00',
    expires_at: '2026-12-04T14:00:00+00:00',
    scope: {
      source: 'discourse',
      query: 'Arda Güler',
      language: 'tr',
      sources: ['bluesky', 'mastodon'],
      nlp_engine: 'hybrid_gpu',
    },
    result: {
      kind: 'discourse',
      data: {
        query: 'Arda Güler',
        language: 'tr',
        sources_requested: ['bluesky', 'mastodon'],
        sources_active: ['bluesky'],
        sample_size: 14,
        source_counts: {bluesky: 14, mastodon: 0},
        source_status: {bluesky: {status: 'ok', count: 14}, mastodon: {status: 'empty', count: 0}},
        filtering_funnel: {
          raw_fetched: 68,
          excluded_irrelevant: 12,
          excluded_news_bots: 39,
          excluded_neural_news: 3,
          human_sample_n: 14,
        },
        low_human_sample: false,
        hissiyat_profile: {
          total_analyzed: 14,
          multi_label: true,
          unclassified_count: 2,
          neutral_informational_count: 2,
          neutral_informational_percent: 14.3,
          dimensions: [
            {id: 'experience', count: 3, share_percent: 21.4},
            {id: 'need_question', count: 1, share_percent: 7.1},
            {id: 'concern_critique', count: 2, share_percent: 14.3},
            {id: 'positive_support', count: 8, share_percent: 57.1},
          ],
        },
        nlp_telemetry: gpuTelemetry,
        theme_method: 'tfidf_nmf',
        themes: [{id: 't1', label: 'madrid · performans', size: 9, share_percent: 64.3, keywords: ['madrid', 'performans']}],
        top_keywords: [{term: 'madrid', doc_count: 9}],
        excerpts: [
          {
            id: 'P1',
            source: 'bluesky',
            published_at: '2026-12-03T12:00:00+00:00',
            dimensions: ['positive_support'],
            provenance: 'neural',
            excerpt: 'PRIVATE_POST_BODY @secret_handle must never leak',
          },
        ],
        excerpts_stripped_on_save: false,
        caveat: 'Test caveat',
        collected_at: '2026-12-03T14:00:00+00:00',
      },
    },
  };

  const md = buildMarkdownBriefing(discourseRun, 'tr');
  assert.ok(md.includes('Hibrit GPU · Qwen2.5-3B (RTX 3060)'));
  assert.ok(md.includes('Qwen/Qwen2.5-3B-Instruct'));
  assert.ok(md.includes('4bit-nf4'));
  assert.ok(md.includes('İnsan Söylemi Süzgeci'));
  assert.ok(md.includes('68 tarandı · 42 haber/bot ayıklandı · 12 ilgisiz elendi → N = 14 gerçek insan yorumu'));
  assert.ok(!md.includes('PRIVATE_POST_BODY'));
  assert.ok(!md.includes('@secret_handle'));

  const jsonStr = buildJsonExport(discourseRun);
  assert.ok(!jsonStr.includes('PRIVATE_POST_BODY'));
  assert.ok(!jsonStr.includes('@secret_handle'));
  const parsed = JSON.parse(jsonStr);
  assert.equal(parsed.run.result.data.nlp_telemetry.engine, 'hybrid_gpu_v2');
  assert.equal(parsed.run.result.data.nlp_telemetry.excluded_neural_news, 3);
  assert.equal(parsed.run.result.data.filtering_funnel.human_sample_n, 14);
  assert.deepEqual(parsed.run.result.data.excerpts, []);
});

test('M8 UX polish: 2-option selector, collapsible technical details, zero Georgia serif, widened Methods SVG, and v14 protocol', () => {
  const ps1 = readFileSync(resolve(import.meta.dirname, '../../scripts/start-workspace.ps1'), 'utf8');
  const route = readFileSync(resolve(import.meta.dirname, '../src/app/api/research/[...workspace]/route.ts'), 'utf8');
  const backend = readFileSync(resolve(import.meta.dirname, '../../backend/app/core/research_workspace.py'), 'utf8');
  const methods = readFileSync(resolve(import.meta.dirname, '../src/app/[locale]/methods/page.tsx'), 'utf8');
  const selector = readFileSync(resolve(import.meta.dirname, '../src/components/nlp-telemetry.tsx'), 'utf8');
  const css = readFileSync(resolve(import.meta.dirname, '../src/app/globals.css'), 'utf8');
  const wsTr = JSON.parse(readFileSync(resolve(import.meta.dirname, '../messages/workspace-tr.json'), 'utf8'));
  const wsEn = JSON.parse(readFileSync(resolve(import.meta.dirname, '../messages/workspace-en.json'), 'utf8'));

  assert.ok(ps1.includes("protocol = 'research-workspace-v17'"));
  assert.ok(ps1.includes('[switch]$EnableGpuNlp'));
  assert.ok(route.includes("workspaceProtocol = 'research-workspace-v17'"));
  assert.ok(backend.includes('WORKSPACE_PROTOCOL = "research-workspace-v17"'));

  // Exactly 2 <option> elements in NlpEngineSelector + collapsible technical details disclosure
  assert.equal((selector.match(/<option\s+value=/g) || []).length, 2);
  assert.ok(selector.includes('nlp-tech-details'));
  assert.ok(!selector.includes('ProvenancePill'));

  // Zero misleading provenance pills (Yapay Zeka / Kural / Birleşik) on comment/segment cards!
  for (const rel of ['../src/components/live-discourse.tsx', '../src/components/unified-360.tsx', '../src/components/text-lab.tsx']) {
    const src = readFileSync(resolve(import.meta.dirname, rel), 'utf8');
    assert.ok(!src.includes('ProvenancePill'), `${rel} must not render ProvenancePill on comment cards`);
  }

  // Widened Methods SVG (zero clipping) + Qwen2.5
  assert.ok(methods.includes('viewBox="0 0 1080 164"'));
  assert.ok(methods.includes('Qwen2.5-Instruct'));
  assert.ok(!methods.includes('mDeBERTa-v3'));

  // Zero legacy Georgia/Times serif typography leaks & balanced CSS braces
  assert.ok(!/Georgia|Times New Roman|Newsreader/i.test(css));
  assert.ok(css.includes('.nlp-tech-details'));
  assert.ok(css.includes('.discourse-funnel-strip'));
  assert.equal((css.match(/\{/g) || []).length, (css.match(/\}/g) || []).length);

  // Accurate /results subtitle describing both 24h session & PostgreSQL saved history
  assert.ok(wsTr.listBody.includes('PostgreSQL'));
  assert.ok(wsEn.listBody.includes('PostgreSQL'));
});
