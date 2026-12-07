export type NlpEngineOption = 'auto' | 'hybrid_gpu' | 'lexical';
export type SegmentProvenance = 'lexical' | 'neural' | 'hybrid' | 'neutral';

export type NlpTelemetry = {
  engine: 'hybrid_gpu_v2' | 'hybrid_gpu_v1' | 'lexical_v1';
  model_id: string | null;
  quantization?: string | null;
  device: string;
  gpu_accelerated: boolean;
  inference_ms: number;
  lexical_labeled_count: number;
  neural_promoted_count: number;
  lexical_vetoed_count?: number;
  excluded_neural_news?: number;
  fallback_reason: string | null;
};

export type NlpCapabilities = {
  active_engine: 'hybrid_gpu_v2' | 'hybrid_gpu_v1' | 'lexical_v1';
  configured_mode: NlpEngineOption;
  gpu_available: boolean;
  gpu_name: string | null;
  model_id: string;
  model_loaded: boolean;
  quantization?: string | null;
  without_model_mode: boolean;
};

export function isHybridGpuEngine(engine: string | null | undefined): boolean {
  return Boolean(engine && engine.startsWith('hybrid_gpu'));
}

export function shortModelTag(modelId: string | null | undefined): string | null {
  if (!modelId) return null;
  const trimmed = modelId.trim();
  if (!trimmed) return null;
  if (/qwen2\.5-3b/i.test(trimmed)) return 'Qwen2.5-3B';
  if (/qwen2\.5-1\.5b/i.test(trimmed)) return 'Qwen2.5-1.5B';
  if (/qwen2\.5/i.test(trimmed)) return 'Qwen2.5';
  if (/mdeberta-v3/i.test(trimmed)) return 'mDeBERTa-v3';
  const base = trimmed.includes('/') ? trimmed.slice(trimmed.lastIndexOf('/') + 1) : trimmed;
  return base.slice(0, 28) || null;
}

export function shortGpuName(device: string | null | undefined): string {
  if (!device) return 'GPU';
  let clean = device;
  if (clean.includes('(') && clean.includes(')')) {
    clean = clean.slice(clean.indexOf('(') + 1, clean.lastIndexOf(')'));
  }
  clean = clean
    .replace(/NVIDIA GeForce\s+/i, '')
    .replace(/\s+Laptop GPU/i, '')
    .replace(/\s+GPU$/i, '')
    .trim();
  return clean || 'CUDA GPU';
}

export function formatDurationCompact(ms: number, locale: 'tr' | 'en'): string {
  if (ms >= 1000) {
    const secs = (ms / 1000).toFixed(1);
    return locale === 'tr' ? `${secs} sn` : `${secs} s`;
  }
  return `${Math.max(0, Math.round(ms))} ms`;
}

/** Plain-language primary badge shown to everyday users in result views. */
export function formatSimpleEnginePill(telemetry: NlpTelemetry, locale: 'tr' | 'en'): string {
  if (telemetry.gpu_accelerated && isHybridGpuEngine(telemetry.engine)) {
    return locale === 'tr' ? '✦ Derin Yapay Zeka Analizi' : '✦ Deep AI Analysis';
  }
  return locale === 'tr' ? '⚡ Hızlı Temel Analiz' : '⚡ Fast Basic Analysis';
}

/** Discreet technical summary shown inside collapsible Technical Details (for thesis jury / exports). */
export function formatTechnicalDetailsText(telemetry: NlpTelemetry, locale: 'tr' | 'en'): string {
  const lex = telemetry.lexical_labeled_count;
  const lift = telemetry.neural_promoted_count;
  const veto = telemetry.lexical_vetoed_count ?? 0;
  const dur = formatDurationCompact(telemetry.inference_ms, locale);
  if (telemetry.gpu_accelerated && isHybridGpuEngine(telemetry.engine)) {
    const gpu = shortGpuName(telemetry.device);
    const model = shortModelTag(telemetry.model_id) ?? 'Qwen2.5';
    if (locale === 'tr') {
      const vetoPart = veto > 0 ? ` · ${veto} düzeltme` : '';
      return `${model} · ${gpu} · Sözlük: ${lex} · Yapay Zeka Katkısı: +${lift}${vetoPart} · ${dur}`;
    }
    const vetoPart = veto > 0 ? ` · ${veto} vetoed` : '';
    return `${model} · ${gpu} · Lexical: ${lex} · AI Lift: +${lift}${vetoPart} · ${dur}`;
  }
  return locale === 'tr'
    ? `Kural tabanlı motor · Eşleşen: ${lex} · ${dur}`
    : `Rule-based engine · Matched: ${lex} · ${dur}`;
}

/** Full technical engine string retained for Markdown/JSON briefings and compare tables. */
export function formatEngineBadgeText(telemetry: NlpTelemetry, locale: 'tr' | 'en'): string {
  if (telemetry.gpu_accelerated && isHybridGpuEngine(telemetry.engine)) {
    const gpu = shortGpuName(telemetry.device);
    const model = shortModelTag(telemetry.model_id);
    if (model) {
      return locale === 'tr' ? `⚡ Hibrit GPU · ${model} (${gpu})` : `⚡ Hybrid GPU · ${model} (${gpu})`;
    }
    return locale === 'tr' ? `⚡ Hibrit GPU · ${gpu}` : `⚡ Hybrid GPU · ${gpu}`;
  }
  return locale === 'tr' ? 'Hızlı Temel Analiz (Sözlük v1)' : 'Fast Basic Analysis (Lexical v1)';
}

export function formatNeuralLiftText(telemetry: NlpTelemetry, locale: 'tr' | 'en'): string {
  const lex = telemetry.lexical_labeled_count;
  const lift = telemetry.neural_promoted_count;
  const veto = telemetry.lexical_vetoed_count ?? 0;
  const ms = telemetry.inference_ms;
  if (locale === 'tr') {
    const vetoPart = veto > 0 ? ` · ${veto} düzeltme` : '';
    return `Sözlük: ${lex} · Yapay Zeka Katkısı: +${lift} segment${vetoPart} · ${ms} ms`;
  }
  const vetoPart = veto > 0 ? ` · ${veto} vetoed` : '';
  return `Lexical: ${lex} · AI Lift: +${lift} segments${vetoPart} · ${ms} ms`;
}

/** Everyday provenance pill shown on anonymized excerpt cards. */
export function formatProvenanceLabel(
  provenance: SegmentProvenance | undefined,
  locale: 'tr' | 'en',
): string | null {
  if (!provenance || provenance === 'neutral') return null;
  if (locale === 'tr') {
    if (provenance === 'neural') return 'Yapay Zeka';
    if (provenance === 'hybrid') return 'Birleşik';
    return 'Kural';
  }
  if (provenance === 'neural') return 'AI';
  if (provenance === 'hybrid') return 'Combined';
  return 'Rule';
}

export const nlpCopy = {
  tr: {
    selectorLabel: 'Analiz Derinliği',
    optDeepAi: 'Derin Yapay Zeka Analizi (Önerilen) — İnce anlam, üslup ve bağlamı yakalar',
    optAutoBasic: 'Otomatik (Hızlı Temel Analiz)',
    optFastBasic: 'Hızlı Temel Analiz — Kural tabanlı anlık tarama',
    withoutModelHint: 'Hızlı kural tabanlı tarama etkin. Derin yapay zeka analizi için yerel sunucuyu GPU desteğiyle başlatabilirsiniz.',
    gpuReadyHint: 'Yerel yapay zeka motoru hazır: ince anlamları, üslubu ve gizli haber/bot paylaşımlarını cihazınızda bellek içinde çözümler.',
    techToggle: 'Teknik detay',
    fallbacks: {
      disabled_without_model: 'Sunucu hızlı kural tabanlı modda başlatıldığı için temel tarama kullanıldı.',
      cuda_unavailable: 'Yerel hızlandırıcı bulunamadığı için hızlı temel taramaya geçildi.',
      inference_timeout: 'Süre sınırına ulaşıldığı için hızlı temel tarama ile tamamlandı.',
      model_weights_unavailable: 'Yerel model dosyaları bulunamadığı için hızlı temel tarama kullanıldı.',
      gpu_oom: 'Bellek sınırına ulaşıldığı için hızlı temel taramaya geçildi.',
      default: 'Hızlı kural tabanlı analiz kullanıldı.',
    },
    compareLabel: 'Analiz Motoru / Katkı',
  },
  en: {
    selectorLabel: 'Analysis Depth',
    optDeepAi: 'Deep AI Analysis (Recommended) — Captures nuance, tone, and context',
    optAutoBasic: 'Auto (Fast Basic Analysis)',
    optFastBasic: 'Fast Basic Analysis — Instant rule-based scan',
    withoutModelHint: 'Fast rule-based scanning is active. Start the local server with GPU acceleration enabled for Deep AI Analysis.',
    gpuReadyHint: 'Local AI engine ready: captures nuance, tone, and subtle news/bot posts directly in memory on your machine.',
    techToggle: 'Technical details',
    fallbacks: {
      disabled_without_model: 'Server started in fast rule-based mode; ran basic scan.',
      cuda_unavailable: 'Local accelerator unavailable; fell back cleanly to fast basic scan.',
      inference_timeout: 'Processing budget reached; completed with fast basic scan.',
      model_weights_unavailable: 'Local model weights unavailable; fell back to fast basic scan.',
      gpu_oom: 'Memory safety cap reached; fell back cleanly to fast basic scan.',
      default: 'Ran fast rule-based analysis.',
    },
    compareLabel: 'Analysis Engine / Lift',
  },
} as const;
