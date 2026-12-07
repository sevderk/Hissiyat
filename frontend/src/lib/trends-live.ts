import {isExploreCountry} from './explore-geography.ts';
import type {PeakLag, SeriesAnomaly, SeriesDivergence, SeriesSummary} from './series-analysis.ts';
import type {TrendPoint} from './trends-research.ts';
import type {WikiPageviewResult, WikiPageviewScope} from './wiki-pageviews.ts';

export type LiveTrendsProperty = 'web' | 'images' | 'news' | 'froogle' | 'youtube';

export type LiveTrendsScope = {
  source: 'trends';
  term: string;
  second_term?: string | null;
  start: string;
  end: string;
  geography: string;
  property?: LiveTrendsProperty | null;
  category?: string | null;
  question?: string | null;
};

export type LiveTrendsSeriesSummary = {
  geography: string;
  cadence: 'daily' | 'weekly' | 'monthly' | 'yearly';
  first_period: string;
  last_period: string;
  nonzero: number;
  ambiguous_zero: number;
  missing: number;
  suppressed: number;
  peak_period: string | null;
  peak_ties: number;
  peak_value?: number | null;
  first_value?: number | null;
  last_value?: number | null;
  direction: 'increased' | 'decreased' | 'unchanged' | 'insufficient';
};

export type LiveTrendsSeries = {
  term: string;
  points: TrendPoint[];
  summary: LiveTrendsSeriesSummary;
};

export type LiveTrendsResult = {
  source: 'google_trends_research' | 'fictional_trends_research';
  measurement: 'consistently_scaled_search_interest';
  requested_geography: string;
  geography_label_basis?: 'requested_parameter';
  start_month: string;
  end_month: string;
  cadence: 'daily' | 'weekly' | 'monthly' | 'yearly';
  terms: string[];
  term: string;
  series: LiveTrendsSeries[];
  summary: LiveTrendsSeriesSummary;
  cached?: boolean;
};

export type WikiTrendsScope = {
  source: 'wiki_trends';
  question?: string | null;
  wiki: WikiPageviewScope;
  term: string;
  geography: string;
};

export type WikiTrendsResult = {
  wiki: WikiPageviewResult;
  trends: {
    source: 'google_trends_research' | 'fictional_trends_research';
    measurement: 'consistently_scaled_search_interest';
    term: string;
    requested_geography: string;
    geography_label_basis: 'requested_parameter';
    cadence: 'daily' | 'weekly' | 'monthly' | 'yearly';
    cached?: boolean;
    points: TrendPoint[];
    summary: LiveTrendsSeriesSummary;
  };
  paired_days: number;
  direction: 'same' | 'different' | null;
  directions: ('rising' | 'falling' | 'flat')[];
  summaries: [SeriesSummary, SeriesSummary];
  resolved_at: string;
  collected_at: string;
  trends_ambiguous_zero: number;
  anomalies?: SeriesAnomaly[];
  divergences?: SeriesDivergence[];
  peak_lag?: PeakLag | null;
};

export const featuredGeographies = ['TR', 'worldwide', 'US', 'GB', 'DE', 'FR'] as const;

export const allTrendsGeographies: string[] = [
  'worldwide',
  ...Array.from({length: 676}, (_, index) =>
    String.fromCharCode(65 + Math.floor(index / 26), 65 + (index % 26)),
  ).filter(isExploreCountry),
];

export function currentUtcMonth(now = new Date()) {
  return new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1)).toISOString().slice(0, 7);
}

export function defaultTrendsMonths(now = new Date()) {
  const endDate = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 0));
  const startDate = new Date(Date.UTC(endDate.getUTCFullYear(), endDate.getUTCMonth() - 1, 1));
  return {
    start: startDate.toISOString().slice(0, 7),
    end: endDate.toISOString().slice(0, 7),
  };
}

export function validLiveTrendsTerm(term: string) {
  const cleaned = term.normalize('NFC').trim();
  if (/^\/(?:m|g)\/[a-z0-9_]{1,40}$/.test(cleaned)) return true;
  return (
    [...cleaned].length >= 2 &&
    [...cleaned].length <= 120 &&
    /[\p{L}\p{N}]/u.test(cleaned) &&
    /^[\p{L}\p{N}\p{M} _'’\-]+$/u.test(cleaned)
  );
}

export function liveTrendsMonthError(start: string, end: string, now = new Date()) {
  const month = /^[0-9]{4}-(0[1-9]|1[0-2])$/;
  if (!month.test(start) || !month.test(end)) return 'month_pair_required';
  if (start < '2000-01' || end < '2000-01') return 'month_too_early';
  if (end < start) return 'month_order';
  if (end > currentUtcMonth(now)) return 'month_future';
  const index = (value: string) => Number(value.slice(0, 4)) * 12 + Number(value.slice(5));
  if (index(end) - index(start) >= 60) return 'month_limit_60';
  return null;
}

const DETERMINISTIC_REGION_OVERRIDES: Record<string, {tr: string; en: string}> = {
  CQ: {tr: 'Sark', en: 'Sark'},
};

export function formatTrendsGeography(code: string, locale: 'tr' | 'en') {
  if (code === 'worldwide') return locale === 'tr' ? 'Dünya geneli' : 'Worldwide';
  const base = code.split('-')[0];
  const override = DETERMINISTIC_REGION_OVERRIDES[base];
  if (override) {
    const label = override[locale];
    return code.includes('-') ? `${label} (${code})` : label;
  }
  try {
    const names = new Intl.DisplayNames(locale, {type: 'region'});
    const label = names.of(base) ?? code;
    return code.includes('-') ? `${label} (${code})` : label;
  } catch {
    return code;
  }
}

export const liveTrendsCopy = {
  tr: {
    title: 'Google Trends API (Canlı)',
    intro: 'Resmî Google Trends Research API (v1beta) üzerinden bir veya iki arama teriminin zaman içindeki ilgisini doğrudan inceleyin.',
    sourceBadge: 'Google Trends Research API (Canlı)',
    fictionalBadge: 'Google Trends API · Çevrimdışı test',
    question: 'Araştırma sorusu (isteğe bağlı)',
    term: 'Arama terimi',
    termPlaceholder: 'Örn. yapay zeka, gram altın, career',
    compareToggle: 'İkinci bir arama terimiyle karşılaştır',
    secondTerm: 'İkinci arama terimi',
    secondPlaceholder: 'Örn. makine öğrenmesi',
    geography: 'Coğrafya',
    startMonth: 'Başlangıç ayı',
    endMonth: 'Bitiş ayı',
    monthHelp: 'Ocak 2000 ile içinde bulunulan ay arasında en fazla 60 aylık bir dönem seçebilirsiniz.',
    optionalFilters: 'Arama kanalı ve kategori (isteğe bağlı)',
    property: 'Arama kanalı',
    category: 'Kategori kodu (isteğe bağlı)',
    channels: {web: 'Web araması', news: 'Haberler', youtube: 'YouTube', images: 'Görseller', froogle: 'Alışveriş'},
    run: 'Canlı API sorgusunu çalıştır',
    running: 'Google Trends API verileri alınıyor…',
    keyMissingTitle: 'Google Trends API anahtarı henüz eklenmemiş',
    keyMissingBody:
      'Canlı grafikler için yerel backend/.env dosyasına HISSIYAT_GOOGLE_TRENDS_API_KEY satırını ekleyip çalışma alanını yeniden başlatın. Anahtar yalnızca sunucuda okunur; tarayıcıya veya Git deposuna aktarılmaz.',
    keyReady: 'Yerel Google Trends API anahtarı yapılandırıldı ve canlı sorgulara hazır.',
    defaultQuestion: '“{term}” için arama ilgisi seçili dönemde nasıl değişti?',
    compareQuestion: '“{first}” ve “{second}” için arama ilgisi seçili dönemde nasıl karşılaştırıldı?',
    measurementNote:
      'Google Trends Research API, istekler arasında tutarlı ölçeklenmiş göreli arama ilgisi döndürür. Mutlak arama sayısını, benzersiz kişi sayısını veya kamuoyunu ölçmez. Sıfır değerleri düşük hacmi veya gizlilik eşiğini yansıtabilir. Gösterilen coğrafya etiketi API isteğinde belirtilen bölgeye dayanır.',
    chartTitle: 'Zaman içinde arama ilgisi (Google Trends API)',
    selectPeriod: 'Tarih seç',
    missing: 'Eksik',
    ambiguousZero: '0 (düşük hacim veya gizlilik eşiği)',
    indexUnit: 'endeks',
    cadences: {daily: 'Günlük', weekly: 'Haftalık', monthly: 'Aylık', yearly: 'Yıllık'},
    cachedNote: 'Bu sonuç, kotayı korumak için 15 dakikalık yerel bellek önbelleğinden döndürüldü.',
    liveNote: 'Canlı Google Trends Research API (v1beta getGraph) üzerinden alındı.',
    requestedGeoNote: 'Coğrafya etiketi ({geo}), istekte gönderilen restrictions_geo parametresini yansıtır.',
    highestPeriod: 'En yüksek gözlem',
    usablePeriods: 'Sıfır dışı gözlem',
    ambiguousZeros: 'Belirsiz sıfır',
    cadenceLabel: 'Çözünürlük',
    follow: 'Başka bir dönem, bölge veya ikinci bir terimle karşılaştırın.',
    nextLink: 'Yeni canlı Trends sorgusu',
    errors: {
      invalid_term: 'En az 2 karakterli geçerli bir arama terimi girin.',
      invalid_second_term: 'En az 2 karakterli geçerli bir ikinci arama terimi girin.',
      distinct_terms_required: 'Karşılaştırma için iki farklı arama terimi girin.',
      month_pair_required: 'Başlangıç ve bitiş aylarını seçin.',
      month_too_early: 'Ocak 2000 veya daha sonrası bir ay seçin.',
      month_order: 'Bitiş ayı başlangıç ayından önce olamaz.',
      month_future: 'Gelecekteki bir ay seçilemez.',
      month_limit_60: 'En fazla 60 aylık bir aralık seçebilirsiniz.',
      invalid_category: 'Kategori kodu 0-3 biçiminde olmalıdır veya boş bırakılmalıdır.',
    },
    wikiCross: {
      title: 'Wikipedia ve Google Trends API (Canlı)',
      intro: 'Bir Wikipedia maddesinin günlük görüntülemelerini, CSV indirmeden canlı Google Trends API arama ilgisiyle aynı tarihlerde inceleyin.',
      badge: 'Wikipedia × Google Trends API',
      defaultQuestion: '“{article}” Wikipedia görüntülemeleri ve “{term}” canlı arama ilgisi nasıl değişti?',
      termLabel: 'Google Trends arama terimi',
      confirm: 'Seçilen Wikipedia maddesi ile bu arama terimini birlikte incelemeyi onaylıyorum.',
      preview: 'Wikipedia maddesini doğrula',
      run: 'İki canlı kaynağı karşılaştır',
      trendsChart: 'Google Trends API · tutarlı ölçekli arama ilgisi',
      wikiChart: 'Wikipedia · günlük sayfa görüntüleme',
      cadenceMismatch: 'Google Trends API bu dönem için {cadence} çözünürlük döndürdü. Kaynaklar kendi eksenlerinde ayrı gösterilir.',
      limit:
        'Arama ilgisi göreli bir endekstir; sayfa görüntülemeleri benzersiz kişi sayısını vermez ve Wikipedia okuyucularının coğrafyası bilinmez. Zaman içindeki örtüşme nedensellik kanıtı değildir.',
      method:
        'Wikimedia günlük UTC sayfa görüntülemeleri ve Google Trends Research API v1beta getGraph gözlemleri ayrı ölçeklerde eşleştirilir. Eksik değerler ile anlamı belirsiz sıfırlar istatistiksel ortalamalara katılmaz.',
      follow: 'Farklı bir dönem veya konuyla yeni bir çapraz kaynak karşılaştırması başlatın.',
    },
  },
  en: {
    title: 'Google Trends API (Live)',
    intro: 'Query the official Google Trends Research API (v1beta) directly for one or two search terms over time.',
    sourceBadge: 'Google Trends Research API (Live)',
    fictionalBadge: 'Google Trends API · Offline test',
    question: 'Research question (optional)',
    term: 'Search term',
    termPlaceholder: 'E.g. artificial intelligence, gold price, career',
    compareToggle: 'Compare with a second search term',
    secondTerm: 'Second search term',
    secondPlaceholder: 'E.g. machine learning',
    geography: 'Geography',
    startMonth: 'Start month',
    endMonth: 'End month',
    monthHelp: 'Select up to 60 months between January 2000 and the current UTC month.',
    optionalFilters: 'Search channel and category (optional)',
    property: 'Search channel',
    category: 'Category path (optional)',
    channels: {web: 'Web search', news: 'News', youtube: 'YouTube', images: 'Images', froogle: 'Shopping'},
    run: 'Run live API query',
    running: 'Fetching live Google Trends API data…',
    keyMissingTitle: 'Google Trends API key not configured yet',
    keyMissingBody:
      'To fetch live graphs, add HISSIYAT_GOOGLE_TRENDS_API_KEY to your local backend/.env file and restart the workspace. The key is read server-side only and never exposed to the browser or Git.',
    keyReady: 'Local Google Trends API key is configured and ready for live queries.',
    defaultQuestion: 'How did search interest in “{term}” change during the selected period?',
    compareQuestion: 'How did search interest in “{first}” and “{second}” compare during the selected period?',
    measurementNote:
      'Google Trends Research API returns consistently scaled relative search interest across requests. It does not measure absolute search counts, unique people, or public opinion. Zero values may reflect low volume or privacy thresholds. The displayed geography reflects the parameter requested from the API.',
    chartTitle: 'Search interest over time (Google Trends API)',
    selectPeriod: 'Select period',
    missing: 'Missing',
    ambiguousZero: '0 (low volume or privacy threshold)',
    indexUnit: 'index',
    cadences: {daily: 'Daily', weekly: 'Weekly', monthly: 'Monthly', yearly: 'Yearly'},
    cachedNote: 'Served from the 15-minute local in-memory cache to protect API quota.',
    liveNote: 'Retrieved live from Google Trends Research API (v1beta getGraph).',
    requestedGeoNote: 'Geography label ({geo}) reflects the requested restrictions_geo parameter.',
    highestPeriod: 'Highest observation',
    usablePeriods: 'Non-zero periods',
    ambiguousZeros: 'Ambiguous zeros',
    cadenceLabel: 'Resolution',
    follow: 'Compare across another period, geography, or second search term.',
    nextLink: 'New live Trends query',
    errors: {
      invalid_term: 'Enter a valid search term with at least 2 characters.',
      invalid_second_term: 'Enter a valid second search term with at least 2 characters.',
      distinct_terms_required: 'Enter two different search terms to compare.',
      month_pair_required: 'Select both a start and an end month.',
      month_too_early: 'Select January 2000 or later.',
      month_order: 'End month cannot be earlier than start month.',
      month_future: 'Future months cannot be selected.',
      month_limit_60: 'Select at most 60 months.',
      invalid_category: 'Enter a category path like 0-3 or leave blank.',
    },
    wikiCross: {
      title: 'Wikipedia & Live Google Trends API',
      intro: 'Compare daily Wikipedia article pageviews directly against live Google Trends API search interest over the same UTC dates—no CSV download needed.',
      badge: 'Wikipedia × Google Trends API',
      defaultQuestion: 'How did Wikipedia pageviews for “{article}” and live search interest in “{term}” move together?',
      termLabel: 'Google Trends search term',
      confirm: 'I confirm studying this Wikipedia article and search term together.',
      preview: 'Verify Wikipedia article',
      run: 'Compare both live sources',
      trendsChart: 'Google Trends API · consistently scaled search interest',
      wikiChart: 'Wikipedia · daily article pageviews',
      cadenceMismatch: 'Google Trends API returned {cadence} resolution for this window. Both sources are displayed on their own axes.',
      limit:
        'Search interest is a relative index; pageviews do not count unique individuals and Wikipedia reader geography is unknown. Temporal overlap is not proof of causation.',
      method:
        'Wikimedia daily UTC pageviews and Google Trends Research API v1beta getGraph observations are aligned on separate scales. Missing values and ambiguous zeros are excluded from averages.',
      follow: 'Try another time window or compare a related article and search term.',
    },
  },
} as const;
