import type {DiscourseSourceId, LiveDiscourseResult} from './live-discourse.ts';
import type {NlpEngineOption} from './nlp-telemetry.ts';
import type {PeakLag, SeriesAnomaly, SeriesDivergence, SeriesSummary} from './series-analysis.ts';
import type {WikiPageviewResult} from './wiki-pageviews.ts';

export type Unified360Window = '30d' | '60d' | '90d' | 'custom';

export type Unified360Scope = {
  source: 'unified_360';
  topic: string;
  wiki_article?: string | null;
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

export type Unified360SubStatus = {
  status: 'ok' | 'not_configured' | 'no_article' | 'not_found' | 'empty' | 'unavailable';
  error: string | null;
};

export type Unified360TrendsSeries = {
  source: 'google_trends_research' | 'fictional_trends_research';
  measurement: 'consistently_scaled_search_interest';
  term: string;
  requested_geography: string;
  geography_label_basis: 'requested_region';
  cadence: 'daily' | 'weekly' | 'monthly' | 'yearly';
  cached: boolean;
  points: {date: string; value: number | null; status: 'observed' | 'missing' | 'suppressed'}[];
  summary: {
    geography: string;
    cadence: 'daily' | 'weekly' | 'monthly' | 'yearly';
    first_period: string;
    last_period: string;
    direction: 'increased' | 'decreased' | 'unchanged' | 'insufficient';
    nonzero: number;
    ambiguous_zero: number;
    missing: number;
    suppressed: number;
    peak_period: string | null;
    peak_value?: number | null;
    peak_ties: number;
  };
};

export type Unified360Kpis = {
  peak_attention: {
    wiki: {value: number; date: string; title: string; total: number} | null;
    trends: {value: number; date: string; term: string; cadence: string} | null;
  };
  edit_bursts: {
    total_edits: number;
    active_days: number;
    peak_day: string | null;
    peak_edits: number;
    peak_ratio: number;
  } | null;
  peak_lag: PeakLag | null;
  anomaly_count: number;
  discourse_sample: number;
  dominant_hissiyat: {
    id: 'need_question' | 'positive_support' | 'concern_critique' | 'experience' | 'neutral_informational';
    count: number;
    share_percent: number;
  } | null;
};

export type Unified360Result = {
  topic: string;
  language: 'tr' | 'en';
  geo: string;
  window: Unified360Window;
  start: string;
  end: string;
  wiki_auto_resolved: boolean;
  sub_status: {
    wiki: Unified360SubStatus;
    trends: Unified360SubStatus;
    discourse: Unified360SubStatus;
  };
  wiki: WikiPageviewResult | null;
  trends: Unified360TrendsSeries | null;
  paired_days: number;
  direction: 'same' | 'different' | null;
  directions: ('rising' | 'falling' | 'flat')[];
  summaries: SeriesSummary[];
  trends_ambiguous_zero: number;
  anomalies: SeriesAnomaly[];
  divergences: SeriesDivergence[];
  peak_lag: PeakLag | null;
  discourse: LiveDiscourseResult | null;
  kpis: Unified360Kpis;
  resolved_at: string | null;
  collected_at: string;
};

export const unified360Copy = {
  tr: {
    badge: '360° Konu Analizi',
    title: '360° Konu Analizi',
    intro: 'Tek konuda Google Trends, Wikipedia + düzenleme patlamaları, AI Olay Dedektifi ve 4 boyutlu söylem profili paralel çalışır.',
    prefillNote: 'Vaka Galerisinden hazırlandı — parametreleri inceleyip doğrudan başlatabilirsiniz.',
    tabs: {
      overview: 'Genel Bakış & Grafikler',
      events: 'AI Olay Dedektifi',
      discourse: 'Çevrim İçi İnsan Söylemi',
      geo: 'Küresel Harita',
      geoBadge: 'Dünya',
      spikesBadge: '{count} zirve',
      readyBadge: 'Hazır',
      investigateHint: 'Herhangi bir grafik zirve iğnesine tıklayarak doğrudan AI Olay Dedektifi sekmesine geçebilirsiniz.',
    },
    topicLabel: 'Konu veya kavram',
    topicPlaceholder: 'Örn. COP31, GTA VI, Spotify Wrapped, Bitcoin, İstanbul yağış',
    languageLabel: 'Çalışma dili (Wikipedia & Söylem)',
    geoLabel: 'Google Trends bölgesi',
    windowLabel: 'Tarih aralığı',
    windows: {
      '30d': 'Son 30 gün',
      '60d': 'Son 60 gün',
      '90d': 'Son 90 gün',
      custom: 'Özel tarih',
    },
    startLabel: 'Başlangıç tarihi',
    endLabel: 'Bitiş tarihi',
    advancedToggle: 'İsteğe bağlı ayarlar (Wikipedia makale adı & söylem kaynakları)',
    wikiOverrideLabel: 'Wikipedia makale adı (isteğe bağlı — boş bırakırsanız otomatik bulunur)',
    wikiOverridePlaceholder: 'Otomatik eşleştirme için boş bırakın',
    run: '360° Analizi Başlat',
    running: 'Wikipedia, canlı Google Trends ve kamuya açık söylem kaynakları paralel olarak taranıyor…',
    defaultQuestion: '“{topic}” için 360° ilgi, olay ve kamusal söylem görünümü',
    headlineBoth: 'Wikipedia görüntülemeleri, canlı Google Trends ilgisi ve kamuya açık söylem aynı pencerede birleştirildi.',
    headlinePartial: 'Erişilebilen canlı kaynaklar birleştirildi; eksik kaynaklar çalışmayı kesmeden aşağıda işaretlendi.',
    autoResolvedNote: 'Wikipedia makalesi otomatik eşleştirildi',
    sectionA: {
      title: 'Bölüm A — İlgi, Düzenleme ve Olaylar',
      subtitle: 'Arama ilgisi, ansiklopedik okuma, düzenleme hareketliliği ve kanıta dayalı AI Olay Dedektifi.',
      unavailable: 'Bu konu için zaman serisi verisi (Wikipedia veya Google Trends) alınamadı. Alt kaynak durumunu yukarıdan inceleyebilirsiniz.',
      trendsNotConfigured: 'Google Trends API anahtarı yapılandırılmadığı için canlı arama grafiği atlandı; Wikipedia ve söylem analizleri eksiksiz çalıştı.',
      trendsUnavailable: 'Google Trends API geçici olarak yanıt vermedi; diğer kaynaklar eksiksiz gösteriliyor.',
      wikiNotFound: 'Seçilen dilde eşleşen bir Wikipedia makalesi bulunamadı; diğer kaynaklar eksiksiz gösteriliyor.',
      wikiUnavailable: 'Wikimedia API geçici olarak erişilemedi.',
    },
    sectionB: {
      title: 'Bölüm B — Çevrim İçi İnsan Söylemi',
      subtitle: 'Anonimleştirilmiş kamuya açık paylaşımlardan 4 boyutlu söylem profili, temalar ve gazetecilik kalitesinde Gemini özeti.',
      empty: 'Seçilen açık kaynaklarda bu konu ve dil için son paylaşımlar arasında eşleşen içerik bulunamadı.',
      unavailable: 'Canlı söylem kaynaklarına geçici olarak erişilemedi.',
    },
    kpis: {
      peakAttention: 'Zirve İlgi',
      editBursts: 'Vikipedi Düzenleme',
      peakLag: 'Öncülük / Gecikme',
      discourseSample: 'Söylem Örneklemi (N)',
      dominantHissiyat: 'Baskın Hissiyat',
      noData: 'Veri yok',
      editsUnit: 'düzenleme',
      postsUnit: 'paylaşım',
      anomaliesCount: '{count} anomali',
      simultaneous: 'Eş zamanlı zirve',
      neutralLabel: 'Nötr / Kararsız & Bilgi',
    },
    sourceLabels: {
      wiki: 'Wikipedia',
      trends: 'Google Trends',
      discourse: 'Çevrim İçi Söylem',
    },
    subStatusLabels: {
      ok: 'Aktif',
      not_configured: 'Anahtar yok',
      no_article: 'Makale yok',
      not_found: 'Makale yok',
      empty: 'Kayıt yok',
      unavailable: 'Geçici hata',
    },
    caveat: '360° görünümdeki zaman örtüşmeleri nedensellik kanıtlamaz. Wikipedia görüntülemeleri tekil kişileri, Google Trends endeksi mutlak arama sayısını, kamuya açık paylaşımlar ise genel nüfusu temsil etmez.',
    nextPrompt: 'Farklı bir konu veya zaman aralığı için yeni bir 360° çalışma başlatabilirsiniz.',
    nextLink: 'Yeni 360° Analiz',
    errors: {
      invalid_topic: 'Lütfen en az 2 karakterlik anlamlı bir konu girin.',
      invalid_pageview_period: 'Lütfen en fazla 90 günlük geçerli bir tarih aralığı seçin (bitiş en geç 2 gün önce).',
      invalid_input: 'Girdi değerlerini kontrol edip tekrar deneyin.',
    },
  },
  en: {
    badge: '360° Topic Study',
    title: '360° Topic Study',
    intro: 'Run live Google Trends, Wikipedia views + edit bursts, AI Event Detective, and 4-dimension discourse profile in parallel.',
    prefillNote: 'Prefilled from Case Gallery — review the parameters or launch immediately.',
    tabs: {
      overview: 'Overview & Charts',
      events: 'AI Event Detective',
      discourse: 'Online Human Discourse',
      geo: 'Global Map',
      geoBadge: 'World',
      spikesBadge: '{count} spikes',
      readyBadge: 'Ready',
      investigateHint: 'Click any spike pin on the chart to jump straight into AI Event Detective.',
    },
    topicLabel: 'Topic or subject',
    topicPlaceholder: 'E.g. GTA VI, Spotify Wrapped, COP31, EU AI Act, Bitcoin',
    languageLabel: 'Study language (Wikipedia & Discourse)',
    geoLabel: 'Google Trends region',
    windowLabel: 'Date window',
    windows: {
      '30d': 'Last 30 days',
      '60d': 'Last 60 days',
      '90d': 'Last 90 days',
      custom: 'Custom dates',
    },
    startLabel: 'Start date',
    endLabel: 'End date',
    advancedToggle: 'Optional settings (Wikipedia article override & discourse sources)',
    wikiOverrideLabel: 'Wikipedia article title (optional — auto-detected if blank)',
    wikiOverridePlaceholder: 'Leave blank to auto-detect best matching article',
    run: 'Run 360° Study',
    running: 'Collecting Wikipedia, live Google Trends, and public discourse in parallel…',
    defaultQuestion: '360° attention, events, and public discourse overview for “{topic}”',
    headlineBoth: 'Wikipedia pageviews, live Google Trends interest, and public discourse combined on one window.',
    headlinePartial: 'Available live sources were combined; unavailable sources degraded gracefully without aborting the study.',
    autoResolvedNote: 'Wikipedia article auto-resolved',
    sectionA: {
      title: 'Section A — Attention, Edits & Events',
      subtitle: 'Search interest, encyclopedic readership, Wikipedia revision bursts, and source-grounded AI Event Detective.',
      unavailable: 'No time-series data (Wikipedia or Google Trends) could be retrieved for this topic. Check source statuses above.',
      trendsNotConfigured: 'Google Trends API key is not configured, so the live search graph was skipped while Wikipedia and discourse ran cleanly.',
      trendsUnavailable: 'Google Trends API was temporarily unavailable; other sources completed normally.',
      wikiNotFound: 'No matching Wikipedia article was found in this language; other sources completed normally.',
      wikiUnavailable: 'Wikimedia API was temporarily unavailable.',
    },
    sectionB: {
      title: 'Section B — Online Human Discourse',
      subtitle: '4-dimension discourse profile, bilingual theme clusters, and journalistic Gemini summary from PII-scrubbed public posts.',
      empty: 'No recent public posts matched this topic and language across the selected open sources.',
      unavailable: 'Live discourse sources were temporarily unavailable.',
    },
    kpis: {
      peakAttention: 'Peak Attention',
      editBursts: 'Wiki Edit Bursts',
      peakLag: 'Lead / Lag Timing',
      discourseSample: 'Discourse Sample (N)',
      dominantHissiyat: 'Dominant Hissiyat',
      noData: 'Unavailable',
      editsUnit: 'edits',
      postsUnit: 'posts',
      anomaliesCount: '{count} anomalies',
      simultaneous: 'Same-day peak',
      neutralLabel: 'Neutral / Mixed & Info',
    },
    sourceLabels: {
      wiki: 'Wikipedia',
      trends: 'Google Trends',
      discourse: 'Online Human Discourse',
    },
    subStatusLabels: {
      ok: 'Active',
      not_configured: 'Key missing',
      no_article: 'No article',
      not_found: 'No article',
      empty: 'Empty',
      unavailable: 'Unavailable',
    },
    caveat: 'Temporal overlap across 360° sources does not prove causation. Wikipedia pageviews are not unique people, Google Trends values are relative search interest rather than raw query counts, and public discourse posts do not represent the general population.',
    nextPrompt: 'Launch another 360° study for a new topic or date window.',
    nextLink: 'New 360° Study',
    errors: {
      invalid_topic: 'Please enter a valid topic with at least 2 characters.',
      invalid_pageview_period: 'Please select a valid date window of at most 90 days (ending at least 2 days ago).',
      invalid_input: 'Please review the input fields and try again.',
    },
  },
} as const;
