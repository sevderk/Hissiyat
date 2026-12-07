import type {PeakLag, SeriesAnomaly, SeriesDivergence} from './series-analysis.ts';

export type EvidenceSourceType = 'wikipedia_revision' | 'wikipedia_reference' | 'google_news';

export type EvidenceCard = {
  id: string;
  source_type: EvidenceSourceType;
  title: string;
  publisher: string;
  published_date: string;
  url: string;
  snippet?: string;
  relevance_note?: string;
};

export type HypothesisRelationship =
  | 'possible_catalyst'
  | 'concurrent_coverage'
  | 'editorial_update'
  | 'contextual_background';

export type VerifiedHypothesis = {
  claim: string;
  evidence_ids: string[];
  relationship: HypothesisRelationship;
  sources: EvidenceCard[];
};

export type VerificationStats = {
  sources_scanned: number;
  claims_verified: number;
  claims_dropped: number;
  fabricated_urls_blocked: number;
  drop_reasons?: string[];
};

export type VerifiedEventAnalysis = {
  headline: string;
  summary: string;
  hypotheses: VerifiedHypothesis[];
  divergence_or_lag_insight: string | null;
  uncertainty_note: string;
  follow_up_questions: {label: string; rationale: string}[];
  abstained: boolean;
  non_causation_notice: string;
  verification_stats: VerificationStats;
};

export type DateMetric = {
  series_label: string;
  unit: string;
  date: string;
  value: number | null;
  status: string;
  baseline: number | null;
  ratio: number | null;
  z_score: number | null;
  anomaly_kind: 'peak' | 'surge' | 'drop' | null;
};

export type AiErrorInfo = {
  code: string;
  http_status: number | null;
  detail: string;
  model?: string | null;
  tried_models?: string[];
};

export type StageTimingMs = {
  retrieval_ms: number;
  llm_ms: number;
  verification_ms: number;
  total_ms: number;
};

export type EventAnalystResponse = {
  mode: 'explain_date' | 'ai_brief';
  target_date?: string;
  focus_dates?: string[];
  window_start?: string;
  window_end?: string;
  language: 'tr' | 'en';
  ai_status: 'verified' | 'abstained' | 'key_missing' | 'provider_error';
  provider: string | null;
  model: string | null;
  model_used?: string | null;
  ai_error?: AiErrorInfo | null;
  cached?: boolean;
  timing_ms?: StageTimingMs;
  date_metrics?: DateMetric[];
  anomalies: SeriesAnomaly[];
  divergences: SeriesDivergence[];
  peak_lag: PeakLag | null;
  evidence: EvidenceCard[];
  sources_attempted: string[];
  source_warnings: string[];
  non_causation_notice: string;
  analysis: VerifiedEventAnalysis | null;
  verification_stats: VerificationStats;
};

export const eventAnalystCopy = {
  tr: {
    title: 'AI Olay Dedektifi & Araştırma Yorumu',
    subtitle: 'Grafikteki zirvelere tıklayın veya aşağıdaki anomali rozetlerini seçin; sistem ±2 günlük açık kaynak kanıtlarını tarayıp doğrulama kapısından geçirir.',
    investigateDate: 'Bu Zirveyi AI ile Araştır',
    fullBrief: 'Genel AI Araştırma Özeti',
    loadingDate: 'Tarihli kaynaklar taranıyor → Gemini analiz ediyor → Doğrulama kapısından geçiyor…',
    loadingBrief: 'Zirve pencereleri paralel taranıyor → Gemini özetliyor → Doğrulama kapısından geçiyor…',
    timingUnit: 'sn',
    timingTooltip: 'Kaynak: {retrieval} ms · LLM: {llm} ms · Doğrulama: {verify} ms',
    detectedAnomalies: 'Otomatik saptanan zirve ve kırılmalar',
    noAnomalies: 'Belirgin bir tekil zirve saptanmadı; yine de grafikte seçili herhangi bir tarihi araştırabilirsiniz.',
    anomalyKinds: {peak: 'Zirve', surge: 'Sıçrama', drop: 'Düşüş'},
    divergenceTitle: 'Seriler arası ayrışma ve zamanlama',
    peakLagSame: '{first} ve {second} aynı gün ({date}) zirve yaptı.',
    peakLagLead: '{lead}, {other} serisinden {days} gün önce zirve yaptı ({firstDate} → {secondDate}).',
    divergenceChip: '{date} · {leader} ayrıştı',
    gateTitle: 'Kanıt Doğrulama Kapısı',
    gateStats: '{scanned} kaynak tarandı · {verified} iddia doğrulandı',
    gateDropped: '{dropped} doğrulanamayan iddia elendi',
    gateBlockedUrls: '{blocked} uydurma URL engellendi',
    cachedBadge: 'Oturum önbelleği',
    capabilityReady: 'Gemini hazır · {model}',
    capabilityMissing: 'Gemini anahtarı sunucuda algılanmadı',
    keyMissingTitle: 'Gemini API anahtarı sunucuda algılanmadı',
    keyMissingBody: 'Tarihli açık kaynak kanıtları ve anomaliler aşağıda listelendi. Tam yapay zekâ sentezi için yerel backend/.env dosyasına veya PowerShell ortamına HISSIYAT_GEMINI_API_KEY ekleyip -RestartBackend ile yeniden başlatın.',
    providerErrorFallbackNote: 'Gemini sentezi tamamlanamadı, ancak bu tarih penceresi için taranan Wikipedia düzenlemeleri ve Google Haberler kayıtları aşağıda korunarak listelendi.',
    providerErrorTitles: {
      gemini_auth_failed: 'Gemini API anahtarı reddedildi (kimlik doğrulama hatası)',
      gemini_model_not_found: 'Yapılandırılan Gemini modeli bulunamadı',
      gemini_rate_limited: 'Gemini API kota / istek sınırı aşıldı',
      gemini_bad_request: 'Gemini API isteği geçersiz sayıldı',
      gemini_timeout: 'Gemini API yanıtı zaman aşımına uğradı (30 sn)',
      gemini_ssl_error: 'Gemini API TLS/SSL bağlantı hatası',
      gemini_network_error: 'Gemini API sunucusuna ağ bağlantısı kurulamadı',
      gemini_blocked: 'Gemini yanıtı güvenlik filtresi nedeniyle boş döndü',
      gemini_invalid_output: 'Gemini yanıtı beklenen JSON yapısında dönmedi',
      gemini_invalid_model_name: 'HISSIYAT_GEMINI_MODEL değeri geçersiz biçimde',
      gemini_unavailable: 'Gemini API servisine şu anda ulaşılamıyor',
    },
    abstainedBadge: 'Kanıt yetersiz · Çekimser',
    hypothesesHeading: 'Doğrulanmış olay hipotezleri',
    divergenceHeading: 'Ayrışma ve öncül-ardıl zamanlama yorumu',
    uncertaintyHeading: 'Sınırlılık ve belirsizlik notu',
    followUpHeading: 'Önerilen takip soruları',
    evidenceDrawer: 'Taranan tarihli açık kaynaklar ({count})',
    noEvidence: 'Bu ±2 günlük pencerede eşleşen açık kaynak kaydı bulunamadı.',
    relationships: {
      possible_catalyst: 'Olası tetikleyici',
      concurrent_coverage: 'Eşzamanlı haber',
      editorial_update: 'Wikipedia güncellemesi',
      contextual_background: 'Bağlamsal arka plan',
    },
    sourceTypes: {
      wikipedia_revision: 'Wikipedia Düzenlemesi',
      wikipedia_reference: 'Wikipedia Kaynağı',
      google_news: 'Google Haberler',
    },
    windowLabel: 'Kanıt penceresi: {start} – {end}',
  },
  en: {
    title: 'AI Event Detective & Research Brief',
    subtitle: 'Click any spike pin on the chart or select a detected anomaly below to scan ±2-day open sources through the Claim Verification Gate.',
    investigateDate: 'Investigate This Date with AI',
    fullBrief: 'Full AI Research Brief',
    loadingDate: 'Scanning dated sources → Gemini analyzing → Claim Verification Gate…',
    loadingBrief: 'Scanning spike windows in parallel → Gemini summarizing → Claim Verification Gate…',
    timingUnit: 's',
    timingTooltip: 'Retrieval: {retrieval} ms · LLM: {llm} ms · Verify: {verify} ms',
    detectedAnomalies: 'Auto-detected spikes and anomalies',
    noAnomalies: 'No sharp single-day spike was flagged, but you can investigate any selected date on the chart.',
    anomalyKinds: {peak: 'Peak', surge: 'Surge', drop: 'Drop'},
    divergenceTitle: 'Cross-series divergence & peak lag',
    peakLagSame: '{first} and {second} peaked on the same day ({date}).',
    peakLagLead: '{lead} peaked {days} day(s) before {other} ({firstDate} → {secondDate}).',
    divergenceChip: '{date} · {leader} diverged',
    gateTitle: 'Claim Verification Gate',
    gateStats: '{scanned} sources scanned · {verified} claims verified',
    gateDropped: '{dropped} unverified claim(s) dropped',
    gateBlockedUrls: '{blocked} fabricated URL(s) blocked',
    cachedBadge: 'Session cache',
    capabilityReady: 'Gemini ready · {model}',
    capabilityMissing: 'Gemini key not detected by backend',
    keyMissingTitle: 'Gemini API key not detected by backend',
    keyMissingBody: 'Retrieved dated open-source evidence and detected anomalies are shown below. Add HISSIYAT_GEMINI_API_KEY to your local backend/.env file or PowerShell environment and restart with -RestartBackend.',
    providerErrorFallbackNote: 'Gemini synthesis failed, but all dated Wikipedia revisions and Google News records retrieved for this window are preserved below.',
    providerErrorTitles: {
      gemini_auth_failed: 'Gemini API key rejected (authentication error)',
      gemini_model_not_found: 'Configured Gemini model not found',
      gemini_rate_limited: 'Gemini API rate limit / quota reached',
      gemini_bad_request: 'Gemini API rejected the request payload',
      gemini_timeout: 'Gemini API timed out (30s)',
      gemini_ssl_error: 'TLS/SSL error connecting to Gemini API',
      gemini_network_error: 'Network error reaching Gemini API',
      gemini_blocked: 'Gemini response blocked or empty',
      gemini_invalid_output: 'Gemini returned malformed JSON output',
      gemini_invalid_model_name: 'HISSIYAT_GEMINI_MODEL has an invalid format',
      gemini_unavailable: 'Gemini API is currently unreachable',
    },
    abstainedBadge: 'Insufficient corroboration · Abstained',
    hypothesesHeading: 'Verified event hypotheses',
    divergenceHeading: 'Divergence & lead/lag insight',
    uncertaintyHeading: 'Uncertainty & methodological limits',
    followUpHeading: 'Suggested follow-up investigations',
    evidenceDrawer: 'All scanned dated sources ({count})',
    noEvidence: 'No dated open-source records matched within this ±2-day window.',
    relationships: {
      possible_catalyst: 'Possible catalyst',
      concurrent_coverage: 'Concurrent coverage',
      editorial_update: 'Wikipedia edit',
      contextual_background: 'Context',
    },
    sourceTypes: {
      wikipedia_revision: 'Wikipedia Revision',
      wikipedia_reference: 'Wikipedia Citation',
      google_news: 'Google News',
    },
    windowLabel: 'Evidence window: {start} – {end}',
  },
} as const;

export type MergedAnomalyEntry = {
  series_label: string;
  short_label: string;
  ratio: number | null;
  kind: 'peak' | 'surge' | 'drop';
  z_score: number;
  value: number;
};

export type MergedAnomaly = {
  date: string;
  kind: 'peak' | 'surge' | 'drop';
  is_sustained_plateau: boolean;
  is_convergent: boolean;
  combined_score: number;
  primary_series_label?: string;
  entries: MergedAnomalyEntry[];
};

function shortSeriesTag(label: string): string {
  const cleaned = label.trim();
  if (!cleaned) return '';
  const low = cleaned.toLowerCase();
  if (low === 'wikipedia' || low.startsWith('wikipedia ')) return 'Wiki';
  if (low === 'google trends' || low.startsWith('google trends') || low === 'trends') return 'Trends';
  return cleaned;
}

function anomalyProminence(item: SeriesAnomaly): number {
  const ratio = typeof item.ratio === 'number' && Number.isFinite(item.ratio) && item.ratio > 0 ? item.ratio : 1;
  const fold = ratio >= 1 ? ratio : 1 / ratio;
  const weight = Math.max(1, Math.log2(fold + 1));
  return Math.abs(Number(item.z_score) || 0) * weight;
}

/**
 * Merge same-date anomalies across Wikipedia and Google Trends into unified peak pills,
 * ranked by combined prominence across up to `maxDates` distinct calendar dates (default 6).
 */
export function mergeAnomaliesByDate(anomalies: SeriesAnomaly[], maxDates = 6): MergedAnomaly[] {
  const byDate = new Map<string, SeriesAnomaly[]>();
  for (const item of anomalies) {
    if (!item || typeof item.date !== 'string') continue;
    const iso = item.date.slice(0, 10);
    if (!iso) continue;
    const list = byDate.get(iso);
    if (list) list.push(item);
    else byDate.set(iso, [item]);
  }

  const merged: MergedAnomaly[] = [];
  for (const [iso, rawGroup] of byDate.entries()) {
    // Deduplicate by normalized series_label, keeping highest-prominence record per series on that date.
    const perSeries = new Map<string, SeriesAnomaly>();
    for (const item of rawGroup) {
      const key = (item.series_label || '').trim().toLowerCase();
      const prev = perSeries.get(key);
      if (!prev || anomalyProminence(item) > anomalyProminence(prev)) {
        perSeries.set(key, item);
      }
    }
    const members = [...perSeries.values()].sort((a, b) => {
      const aShort = shortSeriesTag(a.series_label || '');
      const bShort = shortSeriesTag(b.series_label || '');
      // Place Wiki before Trends cleanly when both converge on the same date.
      if (aShort === 'Wiki' && bShort === 'Trends') return -1;
      if (aShort === 'Trends' && bShort === 'Wiki') return 1;
      return anomalyProminence(b) - anomalyProminence(a);
    });

    const combinedScore = members.reduce((acc, item) => acc + anomalyProminence(item), 0);
    const kind: 'peak' | 'surge' | 'drop' = members.some(m => m.kind === 'peak')
      ? 'peak'
      : members.some(m => m.kind === 'surge')
        ? 'surge'
        : 'drop';
    const isSustainedPlateau = members.length > 0 && members.every(m => Boolean(m.is_sustained_plateau));
    const entries: MergedAnomalyEntry[] = members.map(m => ({
      series_label: m.series_label || '',
      short_label: shortSeriesTag(m.series_label || ''),
      ratio: m.ratio ?? null,
      kind: m.kind,
      z_score: m.z_score,
      value: m.value,
    }));

    merged.push({
      date: iso,
      kind,
      is_sustained_plateau: isSustainedPlateau,
      is_convergent: entries.length >= 2,
      combined_score: combinedScore,
      primary_series_label: entries.length === 1 && entries[0].series_label ? entries[0].series_label : undefined,
      entries,
    });
  }

  merged.sort((a, b) => {
    if (b.combined_score !== a.combined_score) return b.combined_score - a.combined_score;
    return b.date.localeCompare(a.date);
  });

  return merged.slice(0, Math.max(1, maxDates));
}

export function formatPeakLagText(lag: PeakLag, locale: 'tr' | 'en'): string {
  const copy = eventAnalystCopy[locale];
  const fullFmt = new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeZone: 'UTC'});
  const shortFmt = new Intl.DateTimeFormat(locale, {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const fmtFull = (iso: string) => fullFmt.format(new Date(iso.slice(0, 10) + 'T00:00:00Z'));
  const fmtShort = (iso: string) => shortFmt.format(new Date(iso.slice(0, 10) + 'T00:00:00Z'));

  if (lag.lag_days === 0) {
    return copy.peakLagSame
      .replace('{first}', () => lag.first_series)
      .replace('{second}', () => lag.second_series)
      .replace('{date}', () => fmtFull(lag.first_peak_date));
  }
  const lead = lag.lead_series ?? lag.first_series;
  const other = lead === lag.first_series ? lag.second_series : lag.first_series;
  const firstIso = lag.first_peak_date.slice(0, 10);
  const secondIso = lag.second_peak_date.slice(0, 10);
  const [earlierIso, laterIso] = firstIso <= secondIso ? [firstIso, secondIso] : [secondIso, firstIso];
  return copy.peakLagLead
    .replace('{lead}', () => lead)
    .replace('{other}', () => other)
    .replace('{days}', () => String(lag.abs_lag_days))
    .replace('{firstDate}', () => fmtShort(earlierIso))
    .replace('{secondDate}', () => fmtShort(laterIso));
}
