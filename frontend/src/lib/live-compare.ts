import type {AiErrorInfo, StageTimingMs} from './event-analyst.ts';
import type {
  CollectiveDiscourseSummary,
  DiscourseExcerpt,
  DiscourseSourceId,
  DiscourseTheme,
  HissiyatDimensionId,
  HissiyatProfile,
} from './live-discourse.ts';
import type {NlpEngineOption, NlpTelemetry} from './nlp-telemetry.ts';
import type {PeakLag} from './series-analysis.ts';
import type {Unified360Result, Unified360Window} from './unified-360.ts';

export type CompareSlot = 'A' | 'B' | 'C' | 'D';

export const COMPARE_SLOTS: readonly CompareSlot[] = ['A', 'B', 'C', 'D'];

export const COMPARE_SLOT_COLORS: Record<CompareSlot, string> = {
  A: '#0ea5e9',
  B: '#f59e0b',
  C: '#8b5cf6',
  D: '#10b981',
};

export type LiveCompareScope = {
  source: 'compare_live';
  topics?: string[];
  wiki_articles?: (string | null)[];
  topic_a: string;
  topic_b: string;
  wiki_article_a?: string | null;
  wiki_article_b?: string | null;
  language: 'tr' | 'en';
  ui_locale?: 'tr' | 'en';
  geo: string;
  window: Unified360Window;
  start?: string | null;
  end?: string | null;
  discourse_sources: DiscourseSourceId[];
  nlp_engine?: NlpEngineOption;
  question?: string | null;
};

export type AlignedDualPoint = {
  date: string;
  values?: Partial<Record<CompareSlot, number | null>>;
  a: number | null;
  b: number | null;
  c?: number | null;
  d?: number | null;
};

export type HissiyatDiffRow = {
  id: HissiyatDimensionId | 'neutral_informational';
  by_slot?: Partial<Record<CompareSlot, {pct: number; count: number}>>;
  leader_slot?: CompareSlot | 'tie';
  spread?: number;
  pct_a: number;
  count_a: number;
  pct_b: number;
  count_b: number;
  delta_pct: number;
  leader: 'a' | 'b' | 'tie';
};

export type SharedThemeItem = {
  term: string;
  slots?: CompareSlot[];
  support_by_slot?: Partial<Record<CompareSlot, number>>;
  total_support?: number;
  support_a: number;
  support_b: number;
};

export type ThemeDiff = {
  shared_themes: SharedThemeItem[];
  unique_by_slot?: Partial<Record<CompareSlot, {term: string; support: number}[]>>;
  unique_a_themes: {term: string; support: number}[];
  unique_b_themes: {term: string; support: number}[];
};

export type CompareSideKpi = {
  topic: string;
  wiki_peak: {value: number; date: string; title: string; total: number} | null;
  trends_peak: {value: number; date: string; term: string; cadence: string} | null;
  wiki_edits: {total_edits: number; active_days: number; peak_day: string | null; peak_edits: number; peak_ratio: number} | null;
  merged_anomaly_dates: number;
  anomaly_count: number;
  peak_lag: PeakLag | null;
  discourse_sample: number;
  filtering_funnel?: {
    raw_fetched: number;
    excluded_irrelevant: number;
    excluded_news_bots: number;
    excluded_neural_news: number;
    human_sample_n: number;
  } | null;
  nlp_engine?: string | null;
  gpu_accelerated?: boolean;
  model_label_tr?: string | null;
  model_label_en?: string | null;
  nlp_telemetry?: NlpTelemetry | null;
  dominant_hissiyat?: {id: string; count: number; share_percent: number} | null;
  sub_status?: Unified360Result['sub_status'];
};

export type CompareSideEntry = {
  slot: CompareSlot;
  topic: string;
  child_run_id: string | null;
  kpi: CompareSideKpi;
  hissiyat_profile?: HissiyatProfile | null;
  themes?: DiscourseTheme[];
  top_keywords?: {term: string; doc_count: number}[];
  filtering_funnel?: CompareSideKpi['filtering_funnel'];
  nlp_telemetry?: NlpTelemetry | null;
  sub_status?: Unified360Result['sub_status'];
  excerpts: DiscourseExcerpt[];
  excerpts_stripped_on_save?: boolean;
  collective_summary?: CollectiveDiscourseSummary | null;
  semantic_curated?: boolean;
  sparse_curated_voices?: boolean;
  hidden_low_quality_or_profane?: number;
};

export type CompareKpiMatrix = {
  by_slot?: Partial<Record<CompareSlot, CompareSideKpi>>;
  a: CompareSideKpi;
  b: CompareSideKpi;
  leaders: {
    wiki_total: 'a' | 'b' | 'tie' | null;
    trends_peak: 'a' | 'b' | 'tie' | null;
    wiki_total_slot?: CompareSlot | 'tie' | null;
    trends_peak_slot?: CompareSlot | 'tie' | null;
  };
};

export type LiveCompareResult = {
  topics?: string[];
  topic_a: string;
  topic_b: string;
  language: 'tr' | 'en';
  geo: string;
  window: Unified360Window;
  start: string;
  end: string;
  run_id_a: string | null;
  run_id_b: string | null;
  child_run_ids?: Partial<Record<CompareSlot, string | null>>;
  sides?: CompareSideEntry[];
  side_a: Unified360Result;
  side_b: Unified360Result;
  aligned_series: {
    slots?: CompareSlot[];
    trends: AlignedDualPoint[];
    wiki: AlignedDualPoint[];
    trends_cadence: string;
    trends_days: number;
    wiki_days: number;
  };
  hissiyat_diff: HissiyatDiffRow[];
  theme_diff: ThemeDiff;
  kpi_matrix: CompareKpiMatrix;
  gpu_cap_per_side?: number;
  excerpts_stripped_on_save?: boolean;
  collected_at: string;
};

export type CompareBriefResponse = {
  mode: 'compare_brief';
  language: 'tr' | 'en';
  topics?: string[];
  topic_a: string;
  topic_b: string;
  ai_status: 'verified' | 'key_missing' | 'provider_error';
  model_used: string | null;
  ai_error?: AiErrorInfo | null;
  cached?: boolean;
  brief: {
    headline: string;
    summary: string;
    contrast_bullets: string[];
    caveat: string;
  } | null;
  timing_ms?: Pick<StageTimingMs, 'llm_ms' | 'total_ms'>;
};

export type LiveComparePrefill = {
  topics?: string[];
  wiki_articles?: (string | undefined)[];
  topic_a?: string;
  topic_b?: string;
  wiki_article_a?: string;
  wiki_article_b?: string;
  language?: 'tr' | 'en';
  geo?: string;
  window?: '30d' | '60d' | '90d';
};

export type ComparePresetChip = {
  id: string;
  label: string;
  topics: string[];
  wiki_articles?: (string | undefined)[];
  topic_a: string;
  topic_b: string;
  wiki_article_a?: string;
  wiki_article_b?: string;
  language: 'tr' | 'en';
  geo: string;
  window: '30d' | '60d' | '90d';
};

export function comparePresetChips(locale: 'tr' | 'en'): ComparePresetChip[] {
  const isTr = locale === 'tr';
  return [
    {
      id: 'chatgpt-gemini-claude',
      label: 'ChatGPT vs. Gemini vs. Claude',
      topics: ['ChatGPT', 'Gemini', 'Claude'],
      wiki_articles: ['ChatGPT', 'Google Gemini', 'Claude (AI)'],
      topic_a: 'ChatGPT',
      topic_b: 'Gemini',
      wiki_article_a: 'ChatGPT',
      wiki_article_b: 'Google Gemini',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
    {
      id: 'coding-agents-4way',
      label: 'Cursor vs. Antigravity vs. Codex vs. Claude Code',
      topics: ['Cursor', 'Antigravity', 'Codex', 'Claude Code'],
      wiki_articles: ['Cursor (company)', 'Google Antigravity', 'OpenAI Codex', 'Claude Code'],
      topic_a: 'Cursor',
      topic_b: 'Antigravity',
      wiki_article_a: 'Cursor (company)',
      wiki_article_b: 'Google Antigravity',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
    isTr
      ? {
          id: 'bitcoin-vs-altin',
          label: 'Bitcoin vs. Altın',
          topics: ['Bitcoin', 'Altın'],
          wiki_articles: ['Bitcoin', 'Altın'],
          topic_a: 'Bitcoin',
          topic_b: 'Altın',
          wiki_article_a: 'Bitcoin',
          wiki_article_b: 'Altın',
          language: 'tr',
          geo: 'TR',
          window: '30d',
        }
      : {
          id: 'bitcoin-vs-gold',
          label: 'Bitcoin vs. Gold',
          topics: ['Bitcoin', 'Gold'],
          wiki_articles: ['Bitcoin', 'Gold'],
          topic_a: 'Bitcoin',
          topic_b: 'Gold',
          wiki_article_a: 'Bitcoin',
          wiki_article_b: 'Gold',
          language: 'en',
          geo: 'worldwide',
          window: '30d',
        },
    {
      id: 'switch2-vs-ps5',
      label: 'Nintendo Switch 2 vs. PlayStation 5',
      topics: ['Nintendo Switch 2', 'PlayStation 5'],
      wiki_articles: ['Nintendo Switch 2', 'PlayStation 5'],
      topic_a: 'Nintendo Switch 2',
      topic_b: 'PlayStation 5',
      wiki_article_a: 'Nintendo Switch 2',
      wiki_article_b: 'PlayStation 5',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  ];
}

export const COMPARE_PRESET_CHIPS: ComparePresetChip[] = comparePresetChips('en');

export function resolveCompareSides(data: LiveCompareResult): CompareSideEntry[] {
  if (Array.isArray(data.sides) && data.sides.length >= 2) {
    return data.sides;
  }
  return [
    {
      slot: 'A',
      topic: data.topic_a,
      child_run_id: data.run_id_a,
      kpi: data.kpi_matrix.a,
      hissiyat_profile: data.side_a?.discourse?.hissiyat_profile ?? null,
      themes: data.side_a?.discourse?.themes ?? [],
      top_keywords: data.side_a?.discourse?.top_keywords ?? [],
      filtering_funnel: data.side_a?.discourse?.filtering_funnel ?? null,
      nlp_telemetry: data.side_a?.discourse?.nlp_telemetry ?? data.kpi_matrix.a.nlp_telemetry ?? null,
      sub_status: data.side_a?.sub_status,
      excerpts: data.side_a?.discourse?.excerpts ?? [],
      excerpts_stripped_on_save: Boolean(data.excerpts_stripped_on_save || data.side_a?.discourse?.excerpts_stripped_on_save),
    },
    {
      slot: 'B',
      topic: data.topic_b,
      child_run_id: data.run_id_b,
      kpi: data.kpi_matrix.b,
      hissiyat_profile: data.side_b?.discourse?.hissiyat_profile ?? null,
      themes: data.side_b?.discourse?.themes ?? [],
      top_keywords: data.side_b?.discourse?.top_keywords ?? [],
      filtering_funnel: data.side_b?.discourse?.filtering_funnel ?? null,
      nlp_telemetry: data.side_b?.discourse?.nlp_telemetry ?? data.kpi_matrix.b.nlp_telemetry ?? null,
      sub_status: data.side_b?.sub_status,
      excerpts: data.side_b?.discourse?.excerpts ?? [],
      excerpts_stripped_on_save: Boolean(data.excerpts_stripped_on_save || data.side_b?.discourse?.excerpts_stripped_on_save),
    },
  ];
}

export function pointValueForSlot(pt: AlignedDualPoint, slot: CompareSlot): number | null {
  if (pt.values && Object.prototype.hasOwnProperty.call(pt.values, slot)) {
    const v = pt.values[slot];
    return typeof v === 'number' ? v : null;
  }
  const key = slot.toLowerCase() as 'a' | 'b' | 'c' | 'd';
  const v = pt[key];
  return typeof v === 'number' ? v : null;
}

export function compareLiveHref(params: {
  topics?: string[];
  wikis?: (string | undefined)[];
  topicA?: string;
  topicB?: string;
  lang?: 'tr' | 'en';
  geo?: string;
  days?: '30d' | '60d' | '90d';
  wikiA?: string;
  wikiB?: string;
}): string {
  const qs = new URLSearchParams({
    preset: 'compare',
    lang: params.lang ?? 'en',
    geo: params.geo ?? 'worldwide',
    days: params.days ?? '30d',
  });
  const list = params.topics && params.topics.length >= 2
    ? params.topics.slice(0, 4)
    : [params.topicA ?? '', params.topicB ?? ''].filter(Boolean);
  if (list.length > 2) {
    qs.set('topics', list.join(','));
    if (params.wikis?.some(Boolean)) {
      qs.set('wikis', list.map((_, i) => params.wikis?.[i] ?? '').join('|'));
    }
  } else if (list.length === 2) {
    qs.set('topicA', list[0]);
    qs.set('topicB', list[1]);
    const wA = params.wikis?.[0] ?? params.wikiA;
    const wB = params.wikis?.[1] ?? params.wikiB;
    if (wA) qs.set('wikiA', wA);
    if (wB) qs.set('wikiB', wB);
  }
  return `/research?${qs.toString()}`;
}

export function parseCompareTopicsParam(raw: unknown): string[] | undefined {
  if (typeof raw !== 'string' || !raw.trim()) return undefined;
  const parts = raw
    .split(',')
    .map(s => s.trim().slice(0, 120))
    .filter(Boolean)
    .slice(0, 4);
  return parts.length >= 2 ? parts : undefined;
}

export function parseCompareWikisParam(raw: unknown): (string | undefined)[] | undefined {
  if (typeof raw !== 'string' || !raw.trim()) return undefined;
  return raw
    .split('|')
    .slice(0, 4)
    .map(s => {
      const cleaned = s.trim().slice(0, 200);
      return cleaned || undefined;
    });
}

export function normalizeWindowParam(raw: unknown): '30d' | '60d' | '90d' | undefined {
  if (raw === '30d' || raw === '30') return '30d';
  if (raw === '60d' || raw === '60') return '60d';
  if (raw === '90d' || raw === '90') return '90d';
  return undefined;
}

export const liveCompareCopy = {
  tr: {
    badge: 'CANLI KARŞILAŞTIRMA · 2–4 KONU',
    title: 'Canlı Çoklu Karşılaştırma Stüdyosu (2–4 Konu)',
    subtitle: '2, 3 veya 4 konuyu aynı tarih penceresinde paralel 360° motorla çalıştırın; çok çizgili dikkat grafiği, 4 boyutlu Hissiyat farkı ve ortak/özgün tema matrisini tek ekranda inceleyin.',
    presetsLabel: 'Hızlı karşılaştırma şablonları',
    topicSlot: 'Konu {slot}',
    topicA: 'Konu A',
    topicB: 'Konu B',
    placeholders: [
      'Örn. ChatGPT, COP31, Bitcoin',
      'Örn. Gemini, El Niño, Altın',
      'Örn. Claude, Codex',
      'Örn. Claude Code, Grok',
    ],
    addTopic: '+ Konu Ekle (en fazla 4)',
    removeTopic: 'Konuyu kaldır',
    swap: 'A ↔ B Yer Değiştir',
    languageLabel: 'Söylem & Wikipedia Dili',
    geoLabel: 'Google Trends Bölgesi',
    windowLabel: 'Tarih Aralığı',
    windows: {
      '30d': 'Son 30 gün',
      '60d': 'Son 60 gün',
      '90d': 'Son 90 gün',
      custom: 'Özel aralık',
    },
    advancedSummary: 'İsteğe bağlı Wikipedia başlıkları & analiz derinliği',
    wikiSlot: 'Konu {slot} Wikipedia başlığı (isteğe bağlı)',
    submit: 'Canlı Karşılaştırmayı Başlat ({count} Konu)',
    running: '{count} konu paralel taranıyor (Wikipedia · Google Trends · Çevrim İçi Söylem · RTX GPU)…',
    errorDistinct: 'Karşılaştırma için birbirinden farklı konular girin.',
    errorTopic: 'Her konu en az 2 karakter olmalıdır.',
    open360: '360° Detayını Aç ↗',
    dualChartHeading: 'Çok Çizgili Dikkat Zaman Çizelgesi',
    trendsTab: 'Google Trends',
    wikiTab: 'Wikipedia Görüntüleme',
    chartNoData: 'Bu seri için eşleştirilmiş gözlem bulunamadı.',
    hoverHint: 'Aynı tarihteki tüm konu değerlerini yan yana görmek için grafiğin üzerinde gezinin.',
    kpiHeading: 'Yan Yana Performans & Kapsam Matrisi',
    kpiWikiPeak: 'Wikipedia Zirvesi',
    kpiWikiTotal: 'Toplam Wikipedia Okuması',
    kpiTrendsPeak: 'Google Trends Zirvesi',
    kpiEdits: 'Wikipedia Düzenleme',
    kpiPeaks: 'Birleştirilmiş Zirve Günü',
    kpiSample: 'İnsan Söylem Örneklemi (N)',
    viewsUnit: 'görüntüleme',
    editsUnit: 'düzenleme',
    hissiyatHeading: '4 Boyutlu Hissiyat Karşılaşması',
    hissiyatSub: 'Her boyutta aktif konuların oranları, önde olan konu ve en yüksek–en düşük puan farkı gösterilir.',
    neutralLabel: 'Nötr / Kararsız & Bilgi',
    leadSlot: '{slot} önde · +{spread} puan fark',
    leadTie: 'Dengeli',
    themesHeading: 'Ortak ve Özgün Temalar (Fark Panosu)',
    themesSub: 'İki veya daha fazla konuda kesişen ortak kavramlar ile yalnızca tek bir konuya özgü tartışma başlıkları.',
    onlySide: 'Yalnızca {topic}',
    sharedCenter: 'Ortak Temalar',
    noThemes: 'Bu sütun için belirgin tema bulunamadı.',
    briefHeading: 'AI Karşılaştırma Özeti (Gemini)',
    briefSub: 'Tüm konular arasındaki dikkat ölçeği, zirve zamanlaması ve insan hissiyatı ayrışmasını tek tıkla gazetecilik kalitesinde sentezleyin.',
    briefBtn: 'AI Karşılaştırma Özeti Üret',
    briefLoading: 'Gemini konuların verilerini karşılaştırıyor…',
    briefKeyMissing: 'Gemini API anahtarı sunucuda algılanmadı. Yerel backend/.env dosyasına HISSIYAT_GEMINI_API_KEY ekleyin.',
    excerptsHeading: 'Anonimleştirilmiş İnsan Paylaşımları (Yalnızca RAM)',
    excerptsCol: '{topic} Yorumları',
    excerptsEmpty: 'Bu konu için eşleşen insan paylaşımı bulunamadı.',
    excerptsStripped: 'Gizlilik kuralı gereği ham paylaşımlar PostgreSQL geçmişine kaydedilirken temizlendi; yalnızca anonimleştirilmiş toplulaştırmalar saklanır.',
    newCompare: 'Yeni Canlı Karşılaştırma',
  },
  en: {
    badge: 'LIVE COMPARISON · 2–4 TOPICS',
    title: 'Live Multi-Topic Comparison Studio (2–4 Topics)',
    subtitle: 'Run 2, 3, or 4 full 360° studies on the same date window—inspect multi-line attention curves, 4-dimension Hissiyat face-offs, and shared vs. unique themes in one view.',
    presetsLabel: 'Instant comparison presets',
    topicSlot: 'Topic {slot}',
    topicA: 'Topic A',
    topicB: 'Topic B',
    placeholders: [
      'E.g. ChatGPT, COP31, Bitcoin',
      'E.g. Gemini, El Niño, Gold',
      'E.g. Claude, Codex',
      'E.g. Claude Code, Grok',
    ],
    addTopic: '+ Add Topic (max 4)',
    removeTopic: 'Remove topic',
    swap: 'Swap A ↔ B',
    languageLabel: 'Discourse & Wikipedia Language',
    geoLabel: 'Google Trends Region',
    windowLabel: 'Date Window',
    windows: {
      '30d': 'Last 30 days',
      '60d': 'Last 60 days',
      '90d': 'Last 90 days',
      custom: 'Custom range',
    },
    advancedSummary: 'Optional Wikipedia titles & analysis depth',
    wikiSlot: 'Topic {slot} Wikipedia title (optional)',
    submit: 'Launch Live Comparison ({count} Topics)',
    running: 'Running {count} topics concurrently (Wikipedia · Google Trends · Online Human Discourse · RTX GPU)…',
    errorDistinct: 'Enter distinct topics to compare.',
    errorTopic: 'Every topic must be at least 2 characters.',
    open360: 'Open Full 360° ↗',
    dualChartHeading: 'Multi-Line Attention Timeline',
    trendsTab: 'Google Trends',
    wikiTab: 'Wikipedia Views',
    chartNoData: 'No aligned observations available for this series.',
    hoverHint: 'Hover over the chart to inspect every topic’s exact value on the same date.',
    kpiHeading: 'Side-by-Side KPI & Coverage Matrix',
    kpiWikiPeak: 'Wikipedia Peak',
    kpiWikiTotal: 'Total Wikipedia Views',
    kpiTrendsPeak: 'Google Trends Peak',
    kpiEdits: 'Wikipedia Edits',
    kpiPeaks: 'Distinct Peak Dates',
    kpiSample: 'Human Discourse Sample (N)',
    viewsUnit: 'views',
    editsUnit: 'edits',
    hissiyatHeading: '4-Dimension Hissiyat Multi-Topic Face-Off',
    hissiyatSub: 'Compares every active topic’s share per dimension alongside the leading topic and max–min point spread.',
    neutralLabel: 'Neutral / Mixed & Info',
    leadSlot: '{slot} leads · +{spread} pt spread',
    leadTie: 'Balanced',
    themesHeading: 'Shared vs. Unique Themes (Diff Board)',
    themesSub: 'Concepts appearing across two or more topics alongside distinctive themes unique to each topic.',
    onlySide: 'Only {topic}',
    sharedCenter: 'Shared Themes',
    noThemes: 'No distinctive themes detected for this column.',
    briefHeading: 'AI Comparative Brief (Gemini)',
    briefSub: 'Synthesize attention scale, peak timing, and human sentiment divergence across all topics in one click.',
    briefBtn: 'Generate AI Comparative Brief',
    briefLoading: 'Gemini is contrasting the topics…',
    briefKeyMissing: 'Gemini API key is not configured on the local server. Add HISSIYAT_GEMINI_API_KEY to backend/.env.',
    excerptsHeading: 'Anonymized Human Excerpts (RAM Only)',
    excerptsCol: '{topic} Excerpts',
    excerptsEmpty: 'No matching human excerpts found for this topic.',
    excerptsStripped: 'Raw third-party excerpts were stripped on PostgreSQL save by design; only anonymized aggregates are stored.',
    newCompare: 'New Live Comparison',
  },
} as const;
