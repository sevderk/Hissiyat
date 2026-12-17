import {compareLiveHref} from './live-compare.ts';
import type {DiscourseExcerpt, DiscourseFilteringFunnel, HissiyatProfile} from './live-discourse.ts';
import type {NlpTelemetry} from './nlp-telemetry.ts';

export type PulseRegionId = 'global' | 'TR' | 'US' | 'GB' | 'DE' | 'FR';

export type PulseCategoryId =
  | 'tech_ai'
  | 'culture_media'
  | 'world_news'
  | 'sports'
  | 'economy_science'
  | 'people_society';

export type PulseRegionOption = {
  id: PulseRegionId;
  isoCode: string;
  label: {tr: string; en: string};
  geo: string;
  defaultLang: 'tr' | 'en';
};

export const PULSE_REGIONS: readonly PulseRegionOption[] = [
  {id: 'global', isoCode: 'ALL', label: {tr: 'Dünya Geneli', en: 'Worldwide'}, geo: 'worldwide', defaultLang: 'en'},
  {id: 'TR', isoCode: 'TR', label: {tr: 'Türkiye', en: 'Turkey'}, geo: 'TR', defaultLang: 'tr'},
  {id: 'US', isoCode: 'US', label: {tr: 'ABD', en: 'United States'}, geo: 'US', defaultLang: 'en'},
  {id: 'GB', isoCode: 'GB', label: {tr: 'Birleşik Krallık', en: 'United Kingdom'}, geo: 'GB', defaultLang: 'en'},
  {id: 'DE', isoCode: 'DE', label: {tr: 'Almanya', en: 'Germany'}, geo: 'DE', defaultLang: 'en'},
  {id: 'FR', isoCode: 'FR', label: {tr: 'Fransa', en: 'France'}, geo: 'FR', defaultLang: 'en'},
];

const SHORT_MONTHS_TR = ['', 'Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', 'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara'] as const;
const SHORT_MONTHS_EN = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'] as const;

export function formatPulseShortDate(iso: string | null | undefined, locale: 'tr' | 'en'): string {
  if (!iso || iso.length < 10) return '—';
  const m = Number(iso.slice(5, 7));
  const d = Number(iso.slice(8, 10));
  if (!Number.isInteger(m) || m < 1 || m > 12 || !Number.isInteger(d) || d < 1 || d > 31) return iso;
  return locale === 'tr' ? `${d} ${SHORT_MONTHS_TR[m]}` : `${SHORT_MONTHS_EN[m]} ${d}`;
}

export function formatPulseViews(views: number, locale: 'tr' | 'en'): string {
  const dec = locale === 'tr' ? ',' : '.';
  if (views >= 1_000_000) {
    return `${(views / 1_000_000).toFixed(1).replace('.', dec)}M`;
  }
  if (views >= 1_000) {
    return `${(views / 1_000).toFixed(1).replace('.', dec)}K`;
  }
  return String(Math.round(views));
}

export function pulseRegionMeta(region: PulseRegionId): PulseRegionOption {
  return PULSE_REGIONS.find(r => r.id === region) ?? PULSE_REGIONS[0];
}

export function pulseUnified360Href(
  topic: string,
  wikiArticle: string,
  region: PulseRegionId,
): string {
  const meta = pulseRegionMeta(region);
  const qs = new URLSearchParams({
    preset: 'unified-360',
    topic,
    wiki: wikiArticle,
    lang: meta.defaultLang,
    geo: meta.geo,
    window: '30d',
  });
  return `/research?${qs.toString()}`;
}

export function pulseCompareTopicsHref(topics: string[], region: PulseRegionId): string {
  const meta = pulseRegionMeta(region);
  return compareLiveHref({
    topics: topics.slice(0, 4),
    lang: meta.defaultLang,
    geo: meta.geo,
    days: '30d',
  });
}

export type PulsePeriodOption = {
  id: string;
  label_tr: string;
  label_en: string;
};

export type PulseTopicItem = {
  rank: number;
  topic: string;
  wiki_article: string;
  wiki_edition: string;
  article_url: string;
  category: PulseCategoryId;
  category_label_tr: string;
  category_label_en: string;
  category_color: string;
  summary: string;
  views_total: number;
  peak_date: string;
  peak_views: number;
  surge_ratio: number;
  lift_pct: number;
  fusion_score: number;
  trends_peak: number | null;
  trends_avg: number | null;
  trends_delta_pct: number | null;
  trends_sparkline: number[];
  sparkline: number[];
};

export type PulseCategorySlice = {
  id: PulseCategoryId;
  label_tr: string;
  label_en: string;
  color: string;
  count: number;
  share_percent: number;
};

export type PulseBoardResponse = {
  region: PulseRegionId;
  region_label_tr: string;
  region_label_en: string;
  wiki_edition: string;
  wiki_source_label_tr: string;
  wiki_source_label_en: string;
  geo: string;
  period: string;
  period_label_tr: string;
  period_label_en: string;
  start: string;
  end: string;
  available_periods: PulsePeriodOption[];
  topics: PulseTopicItem[];
  headline_stats: {
    top_topic: {
      topic: string;
      views_total: number;
      fusion_score?: number;
      trends_peak?: number | null;
      trends_delta_pct?: number | null;
      category: PulseCategoryId;
      category_label_tr: string;
      category_label_en: string;
    } | null;
    fastest_rising: {
      topic: string;
      surge_ratio: number;
      peak_date: string;
      lift_pct: number;
    } | null;
    total_views: number;
    topic_count: number;
    trends_matched_count?: number;
    category_mix: PulseCategorySlice[];
  };
  trends_enriched: boolean;
  cached: boolean;
  generated_at: string;
};

export type PulseEvidenceCard = {
  id: string;
  source_type: string;
  publisher: string;
  published_date: string;
  title: string;
  url: string;
  snippet: string;
};

export type PulseRippleConcept = {
  concept: string;
  wiki_article: string;
  views_total: number;
  peak_date: string;
  surge_ratio: number;
  lift_pct: number;
  sparkline: number[];
  timing_relation: 'simultaneous' | 'sequential_1_2d' | 'co_elevated';
  explanation: string;
};

export type PulseExplainResponse = {
  topic: string;
  wiki_article: string;
  region: PulseRegionId;
  period: string;
  locale: 'tr' | 'en';
  peak_date: string;
  ai_status: 'verified' | 'key_missing' | 'provider_error';
  model_used: string | null;
  ai_error?: {code: string; detail?: string} | null;
  why_spiked: string;
  ripple_concepts: PulseRippleConcept[];
  evidence_cards: PulseEvidenceCard[];
  caveat: string;
  cached: boolean;
  timing_ms?: {llm_ms: number; total_ms: number};
};

export type PulseCollectiveSummary = {
  headline: string;
  summary: string;
  key_tensions: string[];
  caveat: string;
  ai_status: 'verified' | 'key_missing' | 'provider_error';
  model_used: string | null;
};

export type PulseStreamResponse = {
  topic: string;
  language: 'tr' | 'en';
  locale?: 'tr' | 'en';
  sample_size: number;
  sources_active: string[];
  hissiyat_profile: HissiyatProfile | null;
  filtering_funnel: DiscourseFilteringFunnel | null;
  hidden_low_quality_or_profane?: number;
  nlp_telemetry: NlpTelemetry | null;
  collective_summary?: PulseCollectiveSummary;
  excerpts: DiscourseExcerpt[];
  sparse_curated_voices?: boolean;
  privacy_mode: 'ram_only';
  cached: boolean;
  collected_at: string;
};

export const pulseCopy = {
  tr: {
    navLabel: 'Gündem Nabzı',
    eyebrow: 'AYLIK GÜNDEM NABZI',
    title: 'Gündem Nabzı',
    subtitle: 'Dünya genelinde ve ülke bazında ayın en çok okunan başlıklarını, artışların kaynaklı nedenlerini, birlikte yükselen kavramları ve kamuoyu tepkisini inceleyin.',
    regionLabel: 'Bölge seçimi',
    periodLabel: 'Dönem seçimi',
    viewGrid: 'Izgara Görünümü',
    viewWrapped: 'Özet Slayt Modu',
    loadingBoard: 'Vikipedi okuma sıralaması ve günlük eğriler hazırlanıyor…',
    retry: 'Tekrar Dene',
    emptyBoard: 'Bu bölge ve dönem için filtrelenmiş başlık bulunamadı.',
    statTopTopic: '#01 En Çok Okunan',
    statFastest: 'En Keskin Zirve',
    statCategoryDna: 'Kategori Dağılımı',
    statTotalViews: 'Toplam İzlenen Okuma',
    fusionScoreLabel: 'İlgi Skoru',
    fusionScoreTooltip: 'Vikipedi okuma ivmesi (%55) ve Google Trends arama ilgisinin (%45) birleşik sıralama ölçütü',
    dualSignalPill: 'Çift Kaynak · Wiki + Trends',
    wikiSurgePill: 'Vikipedi Zirvesi',
    rankingSubtitle: 'Kartlar, Vikipedi okuma hacmi/ivmesi ve Google Trends arama ilgisinin birleşik sıralamasına göre listelenir.',
    ripplePeakUnit: 'Zirve',
    dualSourceBadge: 'Vikipedi + Google Trends',
    wikiLabel: 'Wiki',
    trendsLabel: 'Trends',
    viewsUnit: 'okuma',
    peakLabel: 'Zirve',
    whyBtn: 'Neden ilgi arttı?',
    whyClose: 'Açıklamayı Gizle',
    whyLoading: 'Tarihli haber kaynakları ve bağlantılı kavramların okuma eğrileri doğrulanıyor…',
    whyHeading: 'Neden İlgi Arttı?',
    rippleHeading: 'Zincirleme İlgi — Birlikte Yükselen Kavramlar',
    rippleEmpty: 'Bu konu için belirgin eşzamanlı bağlantılı kavram doğrulanamadı.',
    rippleCompare: 'A vs. B Karşılaştır →',
    evidenceHeading: 'Tarihli Açık Kaynak Kanıtları',
    timingLabels: {
      simultaneous: 'Eşzamanlı zirve',
      sequential_1_2d: '1–3 gün ardışık',
      co_elevated: 'Dönem içi eşlik',
    },
    commentsBtn: 'Canlı Yorumlar',
    open360: '360° ↗',
    compareCheck: '+ Kıyasla',
    compareSelected: 'Seçildi',
    compareTrayLabel: 'Seçili {count} Konuyu Canlı Karşılaştır →',
    compareTrayHint: 'En az 2, en fazla 4 konu seçerek yan yana canlı karşılaştırma başlatın.',
    compareClear: 'Temizle',
    streamHeading: 'Canlı İnsan Söylemi',
    streamSubtitle: 'Bir başlığa tıklayarak kamuoyu özetini, 4 boyutlu söylem profilini ve seçkin bireysel yorumları inceleyin.',
    streamLoadBtn: 'Kamuoyu Söylemini Analiz Et',
    streamLoading: 'İnsan yorumları taranıyor, botlar ve niteliksiz içerikler ayıklanıyor…',
    streamIdleHint: 'Sayfanın hızlı açılması için canlı söylem yalnızca siz istediğinizde çalışır.',
    streamEmpty: 'Bu başlık için açık platformlarda son dönemde yeterli nitelikli insan yorumu bulunamadı.',
    streamFunnel: '{raw} gönderi tarandı · {bots} haber/bot ayıklandı → N = {human} gerçek insan yorumu',
    streamHiddenProfane: '{count} kaba/niteliksiz içerik gizlendi',
    collectiveHeading: 'Kamuoyu Ne Düşünüyor?',
    curatedVoicesHeading: 'Seçkin Nitelikli Örnekler',
    sparseVoicesNote: 'Bu başlıkta açık platformlarda haber/aktarım dışında nitelikli bireysel yorum örneklemi sınırlı kaldı; toplu eğilim yukarıda özetlenmiştir.',
    streamPrivacy: 'Yalnızca RAM gizlilik sınırı: ham sosyal medya gönderileri PostgreSQL’e veya dışa aktarımlara yazılmaz.',
    wrappedPrev: '← Önceki',
    wrappedNext: 'Sonraki →',
    wrappedSlideOf: '{current} / {total}',
    wrappedSlides: {
      s1Eyebrow: '01 · AYLIK ÖZET VE KATEGORİ DAĞILIMI',
      s1Title: '{period} döneminin dikkat haritası',
      s2Eyebrow: '02 · ZİRVEDEKİ KAVRAM',
      s2Title: '#01 {topic}',
      s3Eyebrow: '03 · ÖNE ÇIKAN DİĞER BAŞLIKLAR',
      s3Title: 'Sıralamadaki diğer yükselişler',
      s4Eyebrow: '04 · CANLI İNSAN SÖYLEMİ KESİTİ',
      s4Title: 'İnsanlar #{rank} {topic} hakkında ne söylüyor?',
      s5Eyebrow: '05 · DERİNLEŞTİR VE KIYASLA',
      s5Title: 'Ayın ilk 3 gündemini canlı karşılaştırın',
      s5Body: 'Tek tıkla Canlı Karşılaştırma ekranına geçip dikkat eğrilerini, 4 boyutlu söylem farklarını ve ortak/özgün temaları yan yana görün.',
      s5Cta: 'İlk 3 Konuyu Canlı Karşılaştır →',
    },
    readOnly: 'Gündem Nabzı yalnızca yerel çalışma oturumunda canlı Vikipedi, haber ve söylem kaynaklarıyla çalışır.',
  },
  en: {
    navLabel: 'Monthly Pulse',
    eyebrow: 'MONTHLY PULSE',
    title: 'Monthly Pulse',
    subtitle: 'Track top-read topics worldwide or by country, sourced explanations for each spike, co-rising concepts, and public commentary.',
    regionLabel: 'Region selector',
    periodLabel: 'Period selector',
    viewGrid: 'Studio Grid',
    viewWrapped: 'Summary Deck',
    loadingBoard: 'Loading Wikipedia readership rankings and daily sparklines…',
    retry: 'Retry',
    emptyBoard: 'No filtered topics were returned for this region and period.',
    statTopTopic: '#01 Most Read',
    statFastest: 'Sharpest Surge',
    statCategoryDna: 'Category Mix',
    statTotalViews: 'Total Tracked Reads',
    fusionScoreLabel: 'Interest Score',
    fusionScoreTooltip: 'Combined ranking signal blending Wikipedia reading momentum (55%) and Google Trends search interest (45%)',
    dualSignalPill: 'Dual Signal · Wiki + Trends',
    wikiSurgePill: 'Wikipedia Surge',
    rankingSubtitle: 'Cards are ordered by combined Wikipedia reading volume/surge and Google Trends search interest.',
    ripplePeakUnit: 'Peak',
    dualSourceBadge: 'Wikipedia + Google Trends',
    wikiLabel: 'Wiki',
    trendsLabel: 'Trends',
    viewsUnit: 'reads',
    peakLabel: 'Peak',
    whyBtn: 'Why did it spike?',
    whyClose: 'Hide Explainer',
    whyLoading: 'Gathering dated news sources and verifying co-rising concepts…',
    whyHeading: 'Why Did Interest Spike?',
    rippleHeading: 'Ripple Interest — Connected Concepts That Also Surged',
    rippleEmpty: 'No distinct co-rising connected concepts were verified for this window.',
    rippleCompare: 'Compare A vs. B →',
    evidenceHeading: 'Dated Open-Source Evidence',
    timingLabels: {
      simultaneous: 'Synchronous peak',
      sequential_1_2d: '1–3d sequential',
      co_elevated: 'Co-elevated window',
    },
    commentsBtn: 'Live Comments',
    open360: '360° ↗',
    compareCheck: '+ Compare',
    compareSelected: 'Selected',
    compareTrayLabel: 'Compare {count} Selected Topics Live →',
    compareTrayHint: 'Select 2 to 4 trending topics to launch a live multi-topic comparison.',
    compareClear: 'Clear',
    streamHeading: 'Live Human Discourse',
    streamSubtitle: 'Select any trending topic to inspect the public commentary summary, 4-dimension discourse profile, and curated voices.',
    streamLoadBtn: 'Analyze Public Discourse',
    streamLoading: 'Scanning open platforms and filtering bots and low-quality posts…',
    streamIdleHint: 'Live discourse runs on demand to keep initial page loads fast and GPU load low.',
    streamEmpty: 'No recent substantive human commentary matched this topic across open platforms.',
    streamFunnel: '{raw} posts scanned · {bots} news/bots filtered → N = {human} authentic human posts',
    streamHiddenProfane: '{count} profane/low-quality hidden',
    collectiveHeading: 'What Is the Public Saying?',
    curatedVoicesHeading: 'Curated Substantive Voices',
    sparseVoicesNote: 'Articulate individual commentary beyond news relays is limited for this topic on open public platforms; the aggregate trend is summarized above.',
    streamPrivacy: 'RAM-only privacy boundary: raw third-party posts are never written to PostgreSQL or export files.',
    wrappedPrev: '← Previous',
    wrappedNext: 'Next →',
    wrappedSlideOf: '{current} / {total}',
    wrappedSlides: {
      s1Eyebrow: '01 · MONTHLY SUMMARY & CATEGORY MIX',
      s1Title: 'Attention mix for {period}',
      s2Eyebrow: '02 · TOP OF THE CHART',
      s2Title: '#01 {topic}',
      s3Eyebrow: '03 · RUNNERS-UP & BREAKOUT MOMENTUM',
      s3Title: 'Other notable rises this period',
      s4Eyebrow: '04 · LIVE HUMAN DISCOURSE SNAPSHOT',
      s4Title: 'What people are saying about #{rank} {topic}',
      s5Eyebrow: '05 · GO DEEPER & COMPARE',
      s5Title: 'Compare this period’s top 3 topics live',
      s5Body: 'Jump straight into Live Comparison to inspect aligned attention curves, 4-dimension discourse contrasts, and shared vs. unique themes.',
      s5Cta: 'Compare Top 3 Topics Live →',
    },
    readOnly: 'Monthly Pulse requires the local research workspace to query live Wikipedia, news, and discourse sources.',
  },
} as const;
