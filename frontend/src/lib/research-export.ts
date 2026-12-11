import {formatPeakLagText, type EventAnalystResponse} from './event-analyst.ts';
import {resolveCompareSides} from './live-compare.ts';
import type {DiscourseBriefResponse, LiveDiscourseResult} from './live-discourse.ts';
import {formatEngineBadgeText, formatNeuralLiftText, type NlpTelemetry} from './nlp-telemetry.ts';
import type {Run} from './research-workspace.ts';
import type {PeakLag, SeriesAnomaly, SeriesDivergence} from './series-analysis.ts';
import {countryLabel, type GlobalAttentionResponse} from './world-geo.ts';

export type ExportExtras = {
  eventAnalyses?: EventAnalystResponse[];
  discourseBrief?: DiscourseBriefResponse | null;
  geoMap?: GlobalAttentionResponse | null;
};

const STRIPPED_KEYS = new Set([
  'excerpts',
  'editorial_excerpts',
  'segments',
  'raw_text',
  'file_base64',
  'raw_csv',
  'text_base64',
  'api_key',
  'authorization',
  'cookie',
  'headers',
  'password',
  'secret',
  'token',
]);

const HANDLE_RE = /(^|[\s([{"'“‘])@[\p{L}\p{N}_][\p{L}\p{N}_.-]{1,60}/gu;
const SECRET_RE = /AIza[0-9A-Za-z_-]{10,}|(?:api[_-]?key|x-goog-api-key)\s*[=:]\s*\S+/gi;

const DIM_LABELS = {
  tr: {
    need_question: 'İhtiyaç & Bilgi Arayışı',
    positive_support: 'Olumlu & Destek',
    concern_critique: 'Endişe & Eleştiri',
    experience: 'Deneyim & Gözlem',
    neutral_informational: 'Nötr / Haber & Bilgi Paylaşımı',
  },
  en: {
    need_question: 'Need & Question',
    positive_support: 'Positive & Support',
    concern_critique: 'Concern & Critique',
    experience: 'Experience & Observation',
    neutral_informational: 'Neutral / News & Factual Sharing',
  },
} as const;

const SOURCE_TITLES = {
  tr: {
    unified_360: '360° Konu Analizi',
    compare_live: 'Canlı Çoklu Karşılaştırma',
    wiki_trends: 'Wikipedia + Canlı Google Trends API',
    trends: 'Canlı Google Trends API',
    wiki_pageviews: 'Wikipedia Sayfa Görüntülemeleri',
    wiki_comparison: 'Wikipedia Karşılaştırma',
    wiki_explore: 'Wikipedia + Google Trends CSV',
    explore: 'Google Trends CSV',
    discourse: 'Canlı İnsan Söylemi (Hissiyat)',
    trends_related: 'Google Trends İlgili Aramalar',
    text: 'Yerel Metin Çalışması',
    text_lab: 'Metin & Makale Laboratuvarı',
    simulation: 'Topluluk Simülasyonu',
    trends_simulation: 'Trends Simülasyonu',
  },
  en: {
    unified_360: '360° Topic Study',
    compare_live: 'Live Multi-Topic Comparison',
    wiki_trends: 'Wikipedia + Live Google Trends API',
    trends: 'Live Google Trends API',
    wiki_pageviews: 'Wikipedia Pageviews',
    wiki_comparison: 'Wikipedia Comparison',
    wiki_explore: 'Wikipedia + Google Trends CSV',
    explore: 'Google Trends CSV',
    discourse: 'Live Public Discourse (Hissiyat)',
    trends_related: 'Google Trends Related Queries',
    text: 'Local Text Study',
    text_lab: 'Text & Article Pattern Lab',
    simulation: 'Community Simulation',
    trends_simulation: 'Trends Simulation',
  },
} as const;

export function scrubExportText(value: string): string {
  return value
    .replace(SECRET_RE, '[redacted]')
    .replace(HANDLE_RE, '$1[redacted-handle]')
    .replace(/\r\n/g, '\n')
    .trim();
}

function sanitizeValue(value: unknown, parentKey?: string): unknown {
  if (value === null || value === undefined) return value;
  if (typeof value === 'string') {
    // Keep canonical URLs intact while still guarding against API key leaks.
    if (parentKey === 'url' || parentKey === 'article_url' || parentKey === 'page_url' || parentKey === 'api_url') {
      return value.replace(SECRET_RE, '[redacted]');
    }
    return scrubExportText(value);
  }
  if (typeof value !== 'object') return value;
  if (Array.isArray(value)) {
    return value.map(item => sanitizeValue(item));
  }
  const obj = value as Record<string, unknown>;
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(obj)) {
    const lower = k.toLowerCase();
    if (STRIPPED_KEYS.has(lower)) {
      if (lower === 'excerpts' || lower === 'editorial_excerpts' || lower === 'segments') {
        out[k] = [];
      }
      continue;
    }
    out[k] = sanitizeValue(v, lower);
  }
  if ('excerpts' in obj || 'editorial_excerpts' in obj || 'segments' in obj) {
    out.excerpts_stripped_for_export = true;
  }
  return out;
}

export function sanitizeRunForExport(run: Run): Record<string, unknown> {
  return sanitizeValue(run) as Record<string, unknown>;
}

function runDisplayTitle(run: Run): string {
  if (run.meta?.custom_title) return scrubExportText(run.meta.custom_title);
  const scope = run.scope as Record<string, unknown>;
  if (typeof scope.question === 'string' && scope.question.trim()) return scrubExportText(scope.question);
  if (run.result?.kind === 'unified_360') return scrubExportText(run.result.data.topic);
  if (run.result?.kind === 'compare_live') {
    const topics = run.result.data.topics?.length ? run.result.data.topics : [run.result.data.topic_a, run.result.data.topic_b];
    return scrubExportText(topics.join(' vs. '));
  }
  if (run.result?.kind === 'wiki_trends') return scrubExportText(`${run.result.data.wiki.title} / ${run.result.data.trends.term}`);
  if (run.result?.kind === 'wiki_explore') return scrubExportText(`${run.result.data.wiki.title} / ${String((scope.explore as Record<string, unknown>)?.term ?? '')}`);
  if (run.result?.kind === 'wiki_pageviews') return scrubExportText(run.result.data.title);
  if (run.result?.kind === 'wiki_comparison') return scrubExportText(run.result.data.articles.map(a => a.title).join(' / '));
  if (run.result?.kind === 'discourse') return scrubExportText(run.result.data.query);
  if (run.result?.kind === 'text_lab') return scrubExportText(run.result.data.title);
  if (run.result?.kind === 'trends' && 'series' in run.result.data) {
    return scrubExportText(run.result.data.series.map(s => s.term).join(' / '));
  }
  if (typeof scope.term === 'string') return scrubExportText(scope.term);
  if (typeof scope.topic === 'string') return scrubExportText(scope.topic);
  if (typeof scope.query === 'string') return scrubExportText(scope.query);
  if (typeof scope.title === 'string') return scrubExportText(scope.title);
  return `Hissiyat Study ${run.id.slice(0, 8)}`;
}

export function exportFilename(run: Run, ext: 'md' | 'json'): string {
  const raw = runDisplayTitle(run)
    .replace(/[İI]/g, 'i')
    .replace(/[ı]/g, 'i')
    .replace(/[Şş]/g, 's')
    .replace(/[Ğğ]/g, 'g')
    .replace(/[Üü]/g, 'u')
    .replace(/[Öö]/g, 'o')
    .replace(/[Çç]/g, 'c')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 48) || 'study';
  const stamp = (run.created_at || new Date().toISOString()).slice(0, 10);
  return `hissiyat-${raw}-${stamp}.${ext}`;
}

function fmtNum(value: number | null | undefined, locale: 'tr' | 'en'): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return new Intl.NumberFormat(locale, {maximumFractionDigits: 2}).format(value);
}

function extractSignals(run: Run): {
  anomalies: SeriesAnomaly[];
  divergences: SeriesDivergence[];
  peakLag: PeakLag | null;
} {
  if (run.result?.kind === 'unified_360') {
    return {
      anomalies: run.result.data.anomalies ?? [],
      divergences: run.result.data.divergences ?? [],
      peakLag: run.result.data.peak_lag ?? null,
    };
  }
  if (run.result?.kind === 'wiki_trends' || run.result?.kind === 'wiki_explore') {
    return {
      anomalies: run.result.data.anomalies ?? [],
      divergences: run.result.data.divergences ?? [],
      peakLag: run.result.data.peak_lag ?? null,
    };
  }
  return {
    anomalies: run.analysis?.anomalies ?? [],
    divergences: run.analysis?.divergences ?? [],
    peakLag: run.analysis?.peak_lag ?? null,
  };
}

function extractDiscourse(run: Run): LiveDiscourseResult | null {
  if (run.result?.kind === 'discourse') return run.result.data;
  if (run.result?.kind === 'unified_360') return run.result.data.discourse ?? null;
  return null;
}

function extractEditActivities(run: Run): {label: string; total_edits: number; active_days: number; peak_day: string | null; peak_edits: number; peak_ratio: number}[] {
  const out: {label: string; total_edits: number; active_days: number; peak_day: string | null; peak_edits: number; peak_ratio: number}[] = [];
  if (run.result?.kind === 'wiki_pageviews' && run.result.data.edit_activity) {
    out.push({label: run.result.data.title, ...run.result.data.edit_activity});
  } else if (run.result?.kind === 'wiki_comparison') {
    for (const art of run.result.data.articles) {
      if (art.edit_activity) out.push({label: art.title, ...art.edit_activity});
    }
  } else if ((run.result?.kind === 'wiki_trends' || run.result?.kind === 'wiki_explore') && run.result.data.wiki.edit_activity) {
    out.push({label: run.result.data.wiki.title, ...run.result.data.wiki.edit_activity});
  } else if (run.result?.kind === 'unified_360' && run.result.data.wiki?.edit_activity) {
    out.push({label: run.result.data.wiki.title, ...run.result.data.wiki.edit_activity});
  }
  return out;
}

function extractDateRange(run: Run): string {
  const scope = run.scope as Record<string, unknown>;
  if (run.result?.kind === 'unified_360') return `${run.result.data.start} – ${run.result.data.end}`;
  if (run.result?.kind === 'wiki_trends' || run.result?.kind === 'wiki_explore') {
    return `${run.result.data.wiki.start} – ${run.result.data.wiki.end}`;
  }
  if (run.result?.kind === 'wiki_pageviews') return `${run.result.data.start} – ${run.result.data.end}`;
  if (typeof scope.start === 'string' && typeof scope.end === 'string') return `${scope.start} – ${scope.end}`;
  if (run.result?.kind === 'discourse') return run.result.data.collected_at.slice(0, 10);
  if (run.result?.kind === 'text_lab') return run.result.data.collected_at.slice(0, 10);
  return run.created_at.slice(0, 10);
}

function formatTelemetryLines(telemetry: NlpTelemetry | undefined, locale: 'tr' | 'en'): string[] {
  if (!telemetry) return [];
  const tr = locale === 'tr';
  const out: string[] = [];
  out.push(`- **${tr ? 'NLP Motoru' : 'NLP Engine'}:** ${formatEngineBadgeText(telemetry, locale)} (\`${telemetry.engine}\`) · ${scrubExportText(telemetry.device)}`);
  if (telemetry.model_id) {
    const q = telemetry.quantization ? ` (${scrubExportText(telemetry.quantization)})` : '';
    out.push(`- **${tr ? 'Yerel Model' : 'Local Model'}:** \`${scrubExportText(telemetry.model_id)}\`${q}`);
  }
  out.push(`- **${tr ? 'Katman Katkısı (Telemetry)' : 'Layer Telemetry'}:** ${formatNeuralLiftText(telemetry, locale)}`);
  if (telemetry.excluded_neural_news && telemetry.excluded_neural_news > 0) {
    out.push(`- **${tr ? 'Katman 2 Haber/Bot Ayıklama' : 'Layer 2 Neural News/Bot Gate'}:** ${fmtNum(telemetry.excluded_neural_news, locale)}`);
  }
  if (telemetry.fallback_reason) {
    out.push(`- **${tr ? 'Geri Dönüş Nedeni' : 'Fallback Reason'}:** \`${scrubExportText(telemetry.fallback_reason)}\``);
  }
  return out;
}

function formatLagLine(lag: PeakLag, locale: 'tr' | 'en'): string {
  const prefix = locale === 'tr' ? '**Öncülük / Gecikme:**' : '**Lead / Lag:**';
  return `${prefix} ${formatPeakLagText(lag, locale)}`;
}

export function buildMarkdownBriefing(run: Run, locale: 'tr' | 'en', extras?: ExportExtras): string {
  const tr = locale === 'tr';
  const title = runDisplayTitle(run);
  const kindKey = (run.result?.kind ?? run.source) as keyof typeof SOURCE_TITLES.tr;
  const kindLabel = SOURCE_TITLES[locale][kindKey] ?? String(run.source);
  const dateRange = extractDateRange(run);
  const lines: string[] = [];

  lines.push(`# ${title}`);
  lines.push('');
  lines.push(tr ? '> **Hissiyat Araştırma Özeti** — Kanıta dayalı, anonimleştirilmiş yerel dışa aktarım'
    : '> **Hissiyat Research Briefing** — Evidence-grounded, anonymized local export');
  lines.push('');
  lines.push(tr ? '## Çalışma Bilgileri' : '## Study Metadata');
  lines.push('');
  lines.push(`| ${tr ? 'Alan' : 'Field'} | ${tr ? 'Değer' : 'Value'} |`);
  lines.push('| --- | --- |');
  lines.push(`| ${tr ? 'Çalışma Türü' : 'Study Type'} | ${kindLabel} |`);
  lines.push(`| ${tr ? 'Tarih Aralığı' : 'Date Window'} | ${dateRange} |`);
  lines.push(`| ${tr ? 'Oluşturulma' : 'Created At'} | ${run.created_at.slice(0, 19).replace('T', ' ')} UTC |`);
  if (run.saved_at) {
    lines.push(`| ${tr ? 'Yerel Kayıt' : 'Saved At'} | ${run.saved_at.slice(0, 19).replace('T', ' ')} UTC |`);
  }
  if (run.meta?.tags?.length) {
    lines.push(`| ${tr ? 'Etiketler' : 'Tags'} | ${run.meta.tags.map(scrubExportText).join(', ')} |`);
  }
  if (run.meta?.note) {
    lines.push('');
    lines.push(`**${tr ? 'Araştırmacı Notu' : 'Researcher Note'}:** ${scrubExportText(run.meta.note)}`);
  }

  // Executive KPIs
  lines.push('');
  lines.push(tr ? '## Temel Göstergeler (KPI)' : '## Key Metrics (KPI)');
  lines.push('');
  if (run.result?.kind === 'unified_360') {
    const {kpis} = run.result.data;
    if (kpis.peak_attention.wiki) {
      const w = kpis.peak_attention.wiki;
      lines.push(`- **${tr ? 'Wikipedia Zirve Görüntüleme' : 'Wikipedia Peak Pageviews'}:** ${fmtNum(w.value, locale)} (${w.date}) — ${scrubExportText(w.title)}`);
    }
    if (kpis.peak_attention.trends) {
      const t = kpis.peak_attention.trends;
      lines.push(`- **${tr ? 'Google Trends Zirve Endeksi' : 'Google Trends Peak Index'}:** ${fmtNum(t.value, locale)} (${t.date}) — ${scrubExportText(t.term)}`);
    }
    if (kpis.edit_bursts) {
      const e = kpis.edit_bursts;
      lines.push(`- **${tr ? 'Wikipedia Düzenleme Hareketliliği' : 'Wikipedia Edit Activity'}:** ${fmtNum(e.total_edits, locale)} ${tr ? 'düzenleme' : 'edits'} (${e.peak_day ? `${tr ? 'zirve' : 'peak'}: ${e.peak_day}, ${e.peak_edits}` : '—'})`);
    }
    lines.push(`- **${tr ? 'Canlı Söylem Örneklemi' : 'Live Discourse Sample'}:** N = ${fmtNum(kpis.discourse_sample, locale)}`);
    if (kpis.dominant_hissiyat) {
      const dimName = DIM_LABELS[locale][kpis.dominant_hissiyat.id] ?? kpis.dominant_hissiyat.id;
      lines.push(`- **${tr ? 'Baskın Hissiyat Boyutu' : 'Dominant Hissiyat Dimension'}:** ${dimName} (${fmtNum(kpis.dominant_hissiyat.share_percent, locale)}%)`);
    }
  } else if (run.result?.kind === 'wiki_trends') {
    const w = run.result.data.wiki;
    const t = run.result.data.trends;
    lines.push(`- **Wikipedia (${scrubExportText(w.title)}):** ${tr ? 'Zirve' : 'Peak'} ${fmtNum(w.summary.peak_views, locale)} (${w.summary.peak_day}) · ${tr ? 'Toplam' : 'Total'} ${fmtNum(w.summary.total, locale)}`);
    lines.push(`- **Google Trends (${scrubExportText(t.term)}):** ${tr ? 'Eşleşen gün' : 'Paired days'} ${fmtNum(run.result.data.paired_days, locale)}`);
  } else if (run.result?.kind === 'wiki_pageviews') {
    const w = run.result.data;
    lines.push(`- **Wikipedia (${scrubExportText(w.title)}):** ${tr ? 'Zirve' : 'Peak'} ${fmtNum(w.summary.peak_views, locale)} (${w.summary.peak_day}) · ${tr ? 'Toplam' : 'Total'} ${fmtNum(w.summary.total, locale)}`);
  } else if (run.result?.kind === 'wiki_comparison') {
    for (const art of run.result.data.articles) {
      lines.push(`- **${scrubExportText(art.title)}:** ${tr ? 'Zirve' : 'Peak'} ${fmtNum(art.summary.peak_views, locale)} (${art.summary.peak_day}) · ${tr ? 'Toplam' : 'Total'} ${fmtNum(art.summary.total, locale)}`);
    }
  } else if (run.result?.kind === 'trends' && 'series' in run.result.data) {
    for (const s of run.result.data.series) {
      lines.push(`- **${scrubExportText(s.term)}:** ${tr ? 'Zirve' : 'Peak'} ${fmtNum(s.summary.peak_value, locale)} (${s.summary.peak_period ?? '—'}) · ${tr ? 'Sıfır dışı' : 'Nonzero'} ${s.summary.nonzero}/${s.points.length}`);
    }
  } else if (run.result?.kind === 'explore') {
    lines.push(`- **${tr ? 'Arama Terimi' : 'Search Term'}:** ${scrubExportText(run.result.data.term)} (${run.result.data.regions.join(', ')})`);
  } else if (run.result?.kind === 'discourse') {
    lines.push(`- **${tr ? 'Örneklem (N)' : 'Sample Size (N)'}:** ${fmtNum(run.result.data.sample_size, locale)} (${run.result.data.sources_active.join(', ') || '—'})`);
  } else if (run.result?.kind === 'text_lab') {
    const tl = run.result.data;
    lines.push(`- **${tr ? 'Segment Sayısı (N)' : 'Segments (N)'}:** ${fmtNum(tl.segment_count, locale)} (${tl.input_mode.toUpperCase()} · ${tl.segmentation})`);
    lines.push(`- **${tr ? 'Kelime Sayısı & Okuma Süresi' : 'Word Count & Read Time'}:** ${fmtNum(tl.word_count, locale)} ${tr ? 'kelime' : 'words'} (~${fmtNum(tl.estimated_reading_minutes, locale)} ${tr ? 'dk' : 'min'})`);
    lines.push(`- **${tr ? 'Hissiyat Sinyal Yoğunluğu' : 'Hissiyat Signal Density'}:** ${fmtNum(tl.signal_density_pct, locale)}%`);
    if (tl.dominant_dimension) {
      const domName = DIM_LABELS[locale][tl.dominant_dimension.id] ?? tl.dominant_dimension.id;
      lines.push(`- **${tr ? 'Baskın Hissiyat Boyutu' : 'Dominant Hissiyat Dimension'}:** ${domName} (${fmtNum(tl.dominant_dimension.share_percent, locale)}%)`);
    }
    if (tl.nlp_telemetry) {
      lines.push(...formatTelemetryLines(tl.nlp_telemetry, locale));
    } else {
      lines.push(`- **${tr ? 'Aktif NLP Motoru' : 'Active NLP Engine'}:** ${scrubExportText(tr ? tl.model_label_tr : tl.model_label_en)} (\`${tl.nlp_engine}\`)`);
    }
  }

  // Anomalies, Divergences & Peak Lag
  const {anomalies, divergences, peakLag} = extractSignals(run);
  if (anomalies.length > 0 || divergences.length > 0 || peakLag) {
    lines.push('');
    lines.push(tr ? '## Tespit Edilen Anomaliler, Sapmalar ve Gecikme' : '## Detected Anomalies, Divergences & Peak Lag');
    lines.push('');
    if (peakLag) {
      lines.push(formatLagLine(peakLag, locale));
      lines.push('');
    }
    if (anomalies.length > 0) {
      lines.push(`| ${tr ? 'Tarih' : 'Date'} | ${tr ? 'Seri' : 'Series'} | ${tr ? 'Tür' : 'Kind'} | ${tr ? 'Değer' : 'Value'} | ${tr ? 'Oran' : 'Ratio'} | Z |`);
      lines.push('| --- | --- | --- | --- | --- | --- |');
      for (const a of anomalies.slice(0, 8)) {
        const kindStr = a.is_sustained_plateau ? (tr ? 'Sürekli Plato' : 'Sustained Plateau')
          : a.kind === 'drop' ? (tr ? 'Düşüş' : 'Drop')
          : a.kind === 'peak' ? (tr ? 'Zirve' : 'Peak') : (tr ? 'Sıçrama' : 'Surge');
        lines.push(`| ${a.date.slice(0, 10)} | ${scrubExportText(a.series_label || '—')} | ${kindStr} | ${fmtNum(a.value, locale)} | ${a.ratio != null ? `${fmtNum(a.ratio, locale)}×` : '—'} | ${fmtNum(a.z_score, locale)} |`);
      }
    }
    if (divergences.length > 0) {
      lines.push('');
      lines.push(tr ? '### Seriler Arası Sapmalar' : '### Cross-Series Divergences');
      for (const d of divergences.slice(0, 5)) {
        lines.push(`- **${d.date.slice(0, 10)}** — ${scrubExportText(d.leader)} (${fmtNum(d.gap_z, locale)}σ)`);
      }
    }
  }

  // Wikipedia Edit Bursts
  const edits = extractEditActivities(run);
  if (edits.length > 0) {
    lines.push('');
    lines.push(tr ? '## Wikipedia Düzenleme Hareketliliği' : '## Wikipedia Edit Activity');
    lines.push('');
    for (const e of edits) {
      lines.push(`- **${scrubExportText(e.label)}:** ${fmtNum(e.total_edits, locale)} ${tr ? 'toplam düzenleme' : 'total edits'}, ${fmtNum(e.active_days, locale)} ${tr ? 'aktif gün' : 'active days'}${e.peak_day ? `, ${tr ? 'zirve gün' : 'peak day'} ${e.peak_day} (${e.peak_edits}, ${fmtNum(e.peak_ratio, locale)}×)` : ''}`);
    }
  }

  // Generated AI Event Detective Analyses (with clickable verified sources)
  const validEventAnalyses = (extras?.eventAnalyses ?? []).filter(item => item.analysis !== null || item.evidence.length > 0);
  if (validEventAnalyses.length > 0) {
    lines.push('');
    lines.push(tr ? '## AI Olay Dedektifi (Kanıta Dayalı Sentez)' : '## AI Event Detective (Evidence-Grounded Synthesis)');
    for (const item of validEventAnalyses) {
      lines.push('');
      const scopeLabel = item.mode === 'explain_date' && item.target_date
        ? (tr ? `Tarih İncelemesi: ${item.target_date}` : `Date Investigation: ${item.target_date}`)
        : (tr ? 'Genel AI Araştırma Özeti' : 'Overall AI Research Brief');
      lines.push(`### ${scopeLabel}${item.model ? ` (${item.model})` : ''}`);
      lines.push('');
      if (item.analysis) {
        lines.push(`**${scrubExportText(item.analysis.headline)}**`);
        lines.push('');
        lines.push(scrubExportText(item.analysis.summary));
        if (item.analysis.hypotheses.length > 0) {
          lines.push('');
          lines.push(tr ? '**Doğrulanmış Hipotezler:**' : '**Verified Hypotheses:**');
          for (const hyp of item.analysis.hypotheses) {
            const cites = hyp.evidence_ids.map(id => `[${id}]`).join(' ');
            lines.push(`- ${scrubExportText(hyp.claim)} ${cites}`);
          }
        }
        if (item.analysis.divergence_or_lag_insight) {
          lines.push('');
          lines.push(`*${tr ? 'Sapma / Gecikme Yorumu' : 'Divergence / Lag Insight'}:* ${scrubExportText(item.analysis.divergence_or_lag_insight)}`);
        }
        if (item.analysis.uncertainty_note) {
          lines.push('');
          lines.push(`*${tr ? 'Belirsizlik ve Sınırlar' : 'Uncertainty & Limits'}:* ${scrubExportText(item.analysis.uncertainty_note)}`);
        }
      }
      if (item.evidence.length > 0) {
        lines.push('');
        lines.push(tr ? '**Doğrulanmış Kaynaklar:**' : '**Verified Sources:**');
        for (const ev of item.evidence) {
          const safeUrl = ev.url.replace(SECRET_RE, '[redacted]');
          lines.push(`- **[${ev.id}] ${scrubExportText(ev.publisher)}** (${ev.published_date}): [${scrubExportText(ev.title)}](${safeUrl})`);
        }
      }
    }
  }

  // Live Public Hissiyat & Discourse (strictly aggregate — ZERO raw excerpts)
  const discourse = extractDiscourse(run);
  const funnel = discourse?.filtering_funnel;
  if (discourse && (discourse.sample_size > 0 || (funnel && funnel.raw_fetched > 0))) {
    lines.push('');
    lines.push(tr ? '## Canlı Kamuoyu Hissiyatı ve Temalar (Anonim Toplulaştırma)'
      : '## Live Public Hissiyat & Themes (Anonymized Aggregates)');
    lines.push('');
    lines.push(`- **${tr ? 'Analiz Edilen Örneklem' : 'Analyzed Sample'}:** N = ${fmtNum(discourse.sample_size, locale)}`);
    lines.push(`- **${tr ? 'Aktif Kaynaklar' : 'Active Sources'}:** ${discourse.sources_active.join(', ') || '—'}`);
    if (funnel && funnel.raw_fetched > 0) {
      const totalNews = (funnel.excluded_news_bots ?? 0) + (funnel.excluded_neural_news ?? 0);
      lines.push(
        tr
          ? `- **İnsan Söylemi Süzgeci:** ${fmtNum(funnel.raw_fetched, locale)} tarandı · ${fmtNum(totalNews, locale)} haber/bot ayıklandı · ${fmtNum(funnel.excluded_irrelevant, locale)} ilgisiz elendi → N = ${fmtNum(funnel.human_sample_n, locale)} gerçek insan yorumu`
          : `- **Human-Only Funnel:** ${fmtNum(funnel.raw_fetched, locale)} scanned · ${fmtNum(totalNews, locale)} news/bots filtered · ${fmtNum(funnel.excluded_irrelevant, locale)} off-topic excluded → N = ${fmtNum(funnel.human_sample_n, locale)} authentic human posts`,
      );
    }
    lines.push(...formatTelemetryLines(discourse.nlp_telemetry, locale));
    if (discourse.sample_size > 0) {
      lines.push('');
      lines.push(`| ${tr ? 'Hissiyat Boyutu' : 'Hissiyat Dimension'} | ${tr ? 'Paylaşım Sayısı' : 'Count'} | ${tr ? 'Oran (%)' : 'Share (%)'} |`);
      lines.push('| --- | --- | --- |');
      for (const dim of discourse.hissiyat_profile.dimensions) {
        const label = DIM_LABELS[locale][dim.id] ?? dim.id;
        lines.push(`| ${label} | ${fmtNum(dim.count, locale)} | ${fmtNum(dim.share_percent, locale)}% |`);
      }
      const neutralCnt = discourse.hissiyat_profile.neutral_informational_count ?? discourse.hissiyat_profile.unclassified_count;
      const neutralPct = discourse.hissiyat_profile.neutral_informational_percent ?? 0;
      lines.push(`| ${DIM_LABELS[locale].neutral_informational} | ${fmtNum(neutralCnt, locale)} | ${fmtNum(neutralPct, locale)}% |`);

      if (discourse.themes.length > 0) {
        lines.push('');
        lines.push(tr ? '### Öne Çıkan Tema Kümeleri' : '### Dominant Theme Clusters');
        for (const theme of discourse.themes) {
          const kw = theme.keywords.map(scrubExportText).join(', ');
          lines.push(`- **${scrubExportText(theme.label)}** (${fmtNum(theme.size, locale)}, ${fmtNum(theme.share_percent, locale)}%)${kw ? ` — ${kw}` : ''}`);
        }
      }
    }
  }

  // Text & Article Pattern Lab (strictly anonymized aggregates & flow arc — ZERO raw segments)
  if (run.result?.kind === 'text_lab') {
    const tl = run.result.data;
    if (tl.flow_bins.length > 0) {
      lines.push('');
      lines.push(tr ? '## Metin Boyunca Hissiyat Akışı (Başlangıç → Bitiş)' : '## Hissiyat Progression Flow (Beginning → End)');
      lines.push('');
      lines.push(`| ${tr ? 'Bölüm' : 'Section'} | ${tr ? 'Konum' : 'Position'} | N | ${tr ? 'Sinyal %' : 'Signal %'} | ${tr ? 'Deneyim' : 'Experience'} | ${tr ? 'İhtiyaç' : 'Need'} | ${tr ? 'Endişe' : 'Concern'} | ${tr ? 'Destek' : 'Support'} | ${tr ? 'Nötr' : 'Neutral'} |`);
      lines.push('| --- | --- | --- | --- | --- | --- | --- | --- | --- |');
      for (const bin of tl.flow_bins) {
        const lbl = tr ? bin.label_tr : bin.label_en;
        lines.push(`| ${lbl} | ${fmtNum(bin.start_pct, locale)}%–${fmtNum(bin.end_pct, locale)}% | ${bin.segment_count} | ${fmtNum(bin.signal_density_pct, locale)}% | ${fmtNum(bin.shares.experience, locale)}% | ${fmtNum(bin.shares.need_question, locale)}% | ${fmtNum(bin.shares.concern_critique, locale)}% | ${fmtNum(bin.shares.positive_support, locale)}% | ${fmtNum(bin.shares.neutral_informational, locale)}% |`);
      }
    }

    lines.push('');
    lines.push(tr ? '## 4 Boyutlu Hissiyat Profili (Anonim Toplulaştırma)' : '## 4-Dimension Hissiyat Profile (Anonymized Aggregates)');
    lines.push('');
    lines.push(`| ${tr ? 'Hissiyat Boyutu' : 'Hissiyat Dimension'} | ${tr ? 'Segment Sayısı' : 'Segments'} | ${tr ? 'Oran (%)' : 'Share (%)'} |`);
    lines.push('| --- | --- | --- |');
    for (const dim of tl.hissiyat_profile.dimensions) {
      const label = DIM_LABELS[locale][dim.id] ?? dim.id;
      lines.push(`| ${label} | ${fmtNum(dim.count, locale)} | ${fmtNum(dim.share_percent, locale)}% |`);
    }
    const neutralCnt = tl.hissiyat_profile.neutral_informational_count ?? tl.hissiyat_profile.unclassified_count;
    const neutralPct = tl.hissiyat_profile.neutral_informational_percent ?? 0;
    lines.push(`| ${DIM_LABELS[locale].neutral_informational} | ${fmtNum(neutralCnt, locale)} | ${fmtNum(neutralPct, locale)}% |`);

    if (tl.themes.length > 0) {
      lines.push('');
      lines.push(tr ? '### Öne Çıkan Tema Kümeleri (TF-IDF / NMF)' : '### Dominant Theme Clusters (TF-IDF / NMF)');
      for (const theme of tl.themes) {
        const kw = theme.keywords.map(scrubExportText).join(', ');
        lines.push(`- **${scrubExportText(theme.label)}** (${fmtNum(theme.size, locale)}, ${fmtNum(theme.share_percent, locale)}%)${kw ? ` — ${kw}` : ''}`);
      }
    }
    if (tl.top_keywords.length > 0) {
      lines.push('');
      lines.push(`**${tr ? 'Öne Çıkan Anahtar Sözcükler' : 'Top Keywords'}:** ${tl.top_keywords.map(k => `${scrubExportText(k.term)} (${k.doc_count})`).join(', ')}`);
    }
  }

  // Live Multi-Topic Comparison (2–4 Topics — strictly anonymized aggregates, ZERO raw excerpts)
  if (run.result?.kind === 'compare_live') {
    const cmp = run.result.data;
    const sides = resolveCompareSides(cmp);
    const topicNames = sides.map(s => scrubExportText(s.topic));
    const sep = sides.map(() => '---').join(' | ');

    lines.push('');
    lines.push(tr ? '## Yan Yana KPI Karşılaştırması' : '## Side-by-Side KPI Matrix');
    lines.push('');
    lines.push(`| ${tr ? 'Metrik' : 'Metric'} | ${topicNames.join(' | ')} |`);
    lines.push(`| --- | ${sep} |`);
    lines.push(`| ${tr ? 'Wikipedia Zirvesi' : 'Wikipedia Peak'} | ${sides.map(s => s.kpi.wiki_peak ? `${fmtNum(s.kpi.wiki_peak.value, locale)} (${s.kpi.wiki_peak.date})` : '—').join(' | ')} |`);
    lines.push(`| ${tr ? 'Google Trends Zirvesi' : 'Google Trends Peak'} | ${sides.map(s => s.kpi.trends_peak ? `${fmtNum(s.kpi.trends_peak.value, locale)} (${s.kpi.trends_peak.date})` : '—').join(' | ')} |`);
    lines.push(`| ${tr ? 'Wikipedia Düzenleme' : 'Wikipedia Edits'} | ${sides.map(s => s.kpi.wiki_edits ? fmtNum(s.kpi.wiki_edits.total_edits, locale) : '—').join(' | ')} |`);
    lines.push(`| ${tr ? 'Birleştirilmiş Zirve Günü' : 'Distinct Peak Dates'} | ${sides.map(s => fmtNum(s.kpi.merged_anomaly_dates, locale)).join(' | ')} |`);
    lines.push(`| ${tr ? 'İnsan Söylem Örneklemi' : 'Human Discourse Sample'} | ${sides.map(s => `N=${fmtNum(s.kpi.discourse_sample, locale)}`).join(' | ')} |`);

    if (cmp.hissiyat_diff.length > 0) {
      lines.push('');
      lines.push(tr ? '## 4 Boyutlu Hissiyat Karşılaşması' : '## 4-Dimension Hissiyat Face-Off');
      lines.push('');
      lines.push(`| ${tr ? 'Boyut' : 'Dimension'} | ${topicNames.join(' | ')} | ${tr ? 'Lider / Fark' : 'Leader / Spread'} |`);
      lines.push(`| --- | ${sep} | --- |`);
      for (const row of cmp.hissiyat_diff) {
        const label = DIM_LABELS[locale][row.id] ?? row.id;
        const cells = sides.map(s => {
          const cell = row.by_slot?.[s.slot] ?? (s.slot === 'A' ? {pct: row.pct_a, count: row.count_a} : {pct: row.pct_b, count: row.count_b});
          return `${fmtNum(cell.pct, locale)}% (${cell.count})`;
        });
        const spread = row.spread ?? Math.abs(row.delta_pct);
        const leader = row.leader_slot ?? (row.leader === 'a' ? 'A' : row.leader === 'b' ? 'B' : 'tie');
        const leadText = leader === 'tie' ? (tr ? 'Dengeli' : 'Balanced') : `${leader} (+${fmtNum(spread, locale)})`;
        lines.push(`| ${label} | ${cells.join(' | ')} | ${leadText} |`);
      }
    }

    lines.push('');
    lines.push(tr ? '## Ortak ve Özgün Temalar' : '## Shared vs. Unique Themes');
    lines.push('');
    const sharedStr = cmp.theme_diff.shared_themes
      .map(t => {
        const slotTag = t.slots?.length ? ` (${t.slots.join('·')})` : '';
        return `${scrubExportText(t.term)}${slotTag}`;
      })
      .join(', ') || '—';
    lines.push(`- **${tr ? 'Ortak Temalar' : 'Shared Themes'}:** ${sharedStr}`);
    for (const side of sides) {
      const list = cmp.theme_diff.unique_by_slot?.[side.slot]
        ?? (side.slot === 'A' ? cmp.theme_diff.unique_a_themes : side.slot === 'B' ? cmp.theme_diff.unique_b_themes : []);
      const joined = list.map(t => scrubExportText(t.term)).join(', ') || '—';
      lines.push(`- **${tr ? `Yalnızca ${scrubExportText(side.topic)}` : `Only ${scrubExportText(side.topic)}`}:** ${joined}`);
    }
  }

  // Generated AI Discourse / Text Lab Brief
  const dbrief = extras?.discourseBrief?.brief;
  if (dbrief) {
    lines.push('');
    const briefHeading = run.result?.kind === 'text_lab'
      ? (tr ? '## AI Metin & Makale Sentezi (Gemini)' : '## AI Text & Article Synthesis (Gemini)')
      : (tr ? '## AI Söylem Özeti (Gemini)' : '## AI Discourse Brief (Gemini)');
    lines.push(briefHeading);
    lines.push('');
    lines.push(`**${scrubExportText(dbrief.headline)}**`);
    lines.push('');
    lines.push(scrubExportText(dbrief.summary));
    if (dbrief.dominant_themes.length > 0) {
      lines.push('');
      lines.push(tr ? '**Öne Çıkan Gündem Başlıkları:**' : '**Key Discussion Takeaways:**');
      for (const t of dbrief.dominant_themes) {
        lines.push(`- ${scrubExportText(t)}`);
      }
    }
    if (dbrief.caveat) {
      lines.push('');
      lines.push(`*${scrubExportText(dbrief.caveat)}*`);
    }
  }

  // Global Attention Map (if loaded during session)
  const geo = extras?.geoMap;
  if (geo && (geo.wikipedia.status === 'ok' || geo.trends.status === 'ok')) {
    lines.push('');
    lines.push(tr ? '## Küresel İlgi Haritası' : '## Global Attention Map');
    lines.push('');
    lines.push(`- **${tr ? 'Küresel Yayılım Endeksi' : 'Global Spread Index'}:** ${fmtNum(geo.insights.spread.index, locale)} / 100 (${tr ? 'İlk 3 pay' : 'Top-3 share'}: ${fmtNum(geo.insights.spread.top3_share_percent, locale)}%)`);
    if (geo.trends.status === 'ok' && geo.trends.items.length > 0) {
      lines.push('');
      lines.push(tr ? '### Google Trends — Öne Çıkan Ülkeler' : '### Google Trends — Top Countries');
      lines.push(`| # | ${tr ? 'Ülke' : 'Country'} | ${tr ? 'Ort. Endeks' : 'Avg Index'} | ${tr ? 'Pay (%)' : 'Share (%)'} | ${tr ? 'Zirve Gün' : 'Peak Day'} |`);
      lines.push('| --- | --- | --- | --- | --- |');
      for (const item of geo.trends.items.slice(0, 8)) {
        lines.push(`| ${item.rank} | ${countryLabel(item.country, locale)} | ${fmtNum(item.mean_score, locale)} | ${fmtNum(item.share_percent, locale)}% | ${item.peak_day ?? '—'} |`);
      }
    }
    if (geo.wikipedia.status === 'ok' && geo.wikipedia.items.length > 0) {
      lines.push('');
      lines.push(tr ? '### Çok Dilli Wikipedia — Öne Çıkan Sürümler' : '### Multilingual Wikipedia — Top Editions');
      lines.push(`| # | ${tr ? 'Sürüm' : 'Edition'} | ${tr ? 'Toplam Görüntüleme' : 'Total Views'} | ${tr ? 'Pay (%)' : 'Share (%)'} | ${tr ? 'Zirve Gün' : 'Peak Day'} |`);
      lines.push('| --- | --- | --- | --- | --- |');
      for (const item of geo.wikipedia.items.slice(0, 8)) {
        lines.push(`| ${item.rank} | ${tr ? item.label_tr : item.label_en} | ${fmtNum(item.total_views, locale)} | ${fmtNum(item.share_percent, locale)}% | ${item.peak_day ?? '—'} |`);
      }
    }
  }

  // Methodological & Privacy Caveats
  lines.push('');
  lines.push(tr ? '## Metodolojik Sınırlar ve Gizlilik Beyanı' : '## Methodological Caveats & Privacy Statement');
  lines.push('');
  if (tr) {
    lines.push('- **Nedensellik sınırı:** Zaman serisi zirveleri, haber tarihleri ve kamusal söylem arasındaki zamansal örtüşme tek başına nedensellik kanıtlamaz.');
    lines.push('- **Ölçüm ve temsil edicilik sınırı:** Wikipedia görüntülemeleri tekil kişileri göstermez; Google Trends verileri mutlak arama sayısı değil göreli arama ilgisidir; açık platform paylaşımları genel nüfusu temsil etmez.');
    lines.push('- **Gizlilik garantisi:** Bu dışa aktarım dosyası ham üçüncü taraf sosyal medya metinleri, kullanıcı adları (`@handle`) veya API anahtarları içermez.');
  } else {
    lines.push('- **Non-causation boundary:** Temporal alignment between attention spikes, news coverage, and public discourse does not prove causation.');
    lines.push('- **Measurement & representativeness limits:** Wikipedia pageviews do not count unique individuals; Google Trends reflects relative search interest rather than absolute search volume; open-platform discourse is a convenience sample, not a representative population survey.');
    lines.push('- **Privacy guarantee:** This export contains zero raw third-party post excerpts, zero `@handles`, and zero API keys or secrets.');
  }
  lines.push('');

  return lines.join('\n');
}

export function buildJsonExport(run: Run, extras?: ExportExtras): string {
  const payload: Record<string, unknown> = {
    export_format: 'hissiyat-briefing-v1',
    exported_at: new Date().toISOString(),
    privacy_notice: 'Raw third-party discourse excerpts, user handles, and API secrets are strictly excluded from exported files.',
    run: sanitizeRunForExport(run),
  };
  if (extras?.eventAnalyses?.length || extras?.discourseBrief || extras?.geoMap) {
    payload.ai_insights = sanitizeValue({
      event_analyses: extras.eventAnalyses ?? [],
      discourse_brief: extras.discourseBrief ?? null,
    });
    if (extras.geoMap) {
      payload.global_attention_map = sanitizeValue(extras.geoMap);
    }
  }
  return JSON.stringify(payload, null, 2);
}
