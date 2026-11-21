import type {TrendPoint} from './trends-research';

export type WikiPageviewScope = {
  source: 'wiki_pageviews'; edition: 'tr' | 'en'; title: string; start: string; end: string; second_title?: string | null;
  question?: string | null;
};

export type WikiPageviewResult = {
  source: 'wikimedia_analytics'; measurement: 'article_pageviews'; edition: WikiPageviewScope['edition'];
  requested_title: string; title: string; page_id: number; start: string; end: string;
  access: 'all-access'; agent: 'user'; article_url: string; api_url: string; points: TrendPoint[];
  summary: {total: number; observed_days: number; missing_days: number; peak_views: number; peak_day: string; peak_ties: number};
};
export type WikiPreview = {articles: Pick<WikiPageviewResult, 'title' | 'requested_title' | 'article_url' | 'page_id'>[]; resolved_at: string};
export type WikiComparison = {articles: WikiPageviewResult[]; resolved_at: string; collected_at: string};

const dayMillis = 86400000;
export const firstWikiDay = '2015-07-01';
export const lastWikiDay = () => new Date(Date.now() - 2 * dayMillis).toISOString().slice(0, 10);
export const normalizeWikiTitle = (title: string) => title.normalize('NFC').replaceAll('_', ' ').replace(/ +/g, ' ').replace(/^ | $/g, '');

export function wikiWindowError(start: string, end: string, latest: string) {
  const valid = (value: string) => {
    const time = Date.parse(value + 'T00:00:00Z');
    return /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value;
  };
  if (!valid(start) || !valid(end)) return 'dates';
  if (start >= end) return 'order';
  if (start < firstWikiDay || end > latest) return 'bounds';
  if ((Date.parse(end) - Date.parse(start)) / dayMillis >= 90) return 'length';
  return null;
}

export function matchesWikiResult(scope: WikiPageviewScope, data: WikiPageviewResult) {
  if (data.source !== 'wikimedia_analytics' || data.measurement !== 'article_pageviews'
    || data.edition !== scope.edition || data.requested_title !== scope.title || data.start !== scope.start || data.end !== scope.end
    || data.agent !== 'user' || data.access !== 'all-access' || !data.title || !data.summary || !Array.isArray(data.points)
    || !Number.isSafeInteger(data.page_id) || data.page_id <= 0) return false;
  const slug = encodeURIComponent(data.title.replaceAll(' ', '_')).replace(/[!'()*]/g, char => '%' + char.charCodeAt(0).toString(16).toUpperCase());
  const end = (value: string) => value.replaceAll('-', '') + '00';
  if (data.article_url !== `https://${scope.edition}.wikipedia.org/wiki/${slug}`
    || data.api_url !== `https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/${scope.edition}.wikipedia/all-access/user/${slug}/daily/${end(scope.start)}/${end(scope.end)}`
    || data.points.length !== (Date.parse(scope.end) - Date.parse(scope.start)) / dayMillis + 1 || data.points.length > 90) return false;
  let total = 0;
  let observed = 0;
  let peak = -1;
  let ties = 0;
  let peakDay = '';
  for (const [index, point] of data.points.entries()) {
    if (point.date !== new Date(Date.parse(scope.start) + index * dayMillis).toISOString().slice(0, 10)) return false;
    if (point.status === 'missing' && point.value === null) continue;
    if (point.status !== 'observed' || point.value === null || !Number.isSafeInteger(point.value) || point.value < 0) return false;
    total += point.value;
    observed++;
    if (point.value > peak) {peak = point.value; peakDay = point.date; ties = 1;}
    else if (point.value === peak) ties++;
  }
  const summary = data.summary;
  return observed > 0 && Number.isSafeInteger(total) && summary.total === total && summary.observed_days === observed
    && summary.missing_days === data.points.length - observed && summary.peak_views === peak
    && summary.peak_day === peakDay && summary.peak_ties === ties;
}

export const wikiCopy = {
  tr: {
    title: 'Wikipedia’da sayfa ilgisi', intro: 'Bir Wikipedia makalesinin seçtiğiniz dönemdeki günlük görüntüleme sayısını inceleyin.',
    questionField: 'Araştırma sorusu veya konu', questionRequired: 'Araştırma sorusunu veya konuyu yazın.',
    followSingle: 'Aynı makalenin önceki dönemdeki görüntülemeleri nasıl değişti?',
    followComparison: 'İki makalenin görüntüleme farkı önceki dönemde de görüldü mü?',
    article: 'Tam makale başlığı', articleHelp: 'İlgili dilde Wikipedia’da görünen başlığı girin.',
    compare: 'İki makaleyi karşılaştır', second: 'İkinci makalenin tam başlığı', resolve: 'Makale başlıklarını doğrula',
    matched: 'Kullanılacak makaleler', compareRun: 'Bu iki makaleyi karşılaştır',
    compareQuestion: '“{first}” ve “{second}” bu dönemde nasıl farklılaştı?',
    comparisonAnswer: 'Ortak {days} günde “{first}” {a}, “{second}” {b} görüntüleme aldı.',
    comparisonGap: 'Ortak kullanılabilir gün yok. Her seri kendi kapsamıyla gösteriliyor.',
    elapsed: 'Veri alındı', checkedAt: 'Başlıklar doğrulandı',
    edition: 'Wikipedia dil sürümü', editions: {en: 'İngilizce Wikipedia', tr: 'Türkçe Wikipedia'},
    start: 'Başlangıç günü', end: 'Bitiş günü', window: 'UTC. 1 Temmuz 2015’ten itibaren 2–90 gün seçin. Son iki gün için veri gecikebilir.',
    notice: 'Çalıştırdığınızda makale başlığı ve tarih aralığı Wikimedia’ya gönderilir.',
    run: 'Görüntülemeleri araştır', running: 'Wikimedia verisi isteniyor…', source: 'Wikimedia Analytics API',
    question: '“{title}” sayfası bu dönemde kaç kez görüntülendi?',
    answer: 'Veri dönen {days} günde toplam {total} sayfa görüntülemesi.',
    chart: 'Günlük sayfa görüntülemeleri (UTC)', selectDay: 'Grafikte gün seçin', missing: 'Bu gün için veri dönmedi',
    peak: 'En yüksek günlük sayı {value}. İlk görüldüğü gün {date}.',
    gaps: 'Seçilen {days} günün {missing} günü için veri dönmedi.',
    limitations: 'Bir kişi birden fazla görüntüleme oluşturabilir. Görüntülemeler kullanıcının konumunu, arama ilgisini veya görüşünü göstermez.',
    method: 'Wikimedia’nın user olarak sınıflandırdığı trafik, tüm erişim türleri. Seri çözümlenen makale başlığı içindir. Yönlendirme başlıklarının ayrı sayımları eklenmez.',
    resolved: 'Girilen başlık: {title}', articleLink: 'Wikipedia makalesi', dataLink: 'Wikimedia veri kaynağı (JSON)',
    helpLink: 'Ölçüm tanımı ve CC0 lisansı', next: 'Başka bir makale araştır',
    errors: {dates: 'Geçerli iki tarih seçin.', order: 'Bitiş günü başlangıç gününden sonra olmalı.',
      bounds: 'Tarihleri izin verilen aralıkta seçin.', length: 'En fazla 90 gün seçin.', title: 'Tam ve geçerli bir makale başlığı girin.'},
  },
  en: {
    title: 'Wikipedia pageviews', intro: 'See how many daily views a Wikipedia article received in a period you choose.',
    questionField: 'Research question or topic', questionRequired: 'Enter a research question or topic.',
    followSingle: 'How did views of this article change in the preceding period?',
    followComparison: 'Did the difference between the two articles also appear in the preceding period?',
    article: 'Exact article title', articleHelp: 'Enter the title shown on Wikipedia in the relevant language.',
    compare: 'Compare two articles', second: 'Exact title of the second article', resolve: 'Verify article titles',
    matched: 'Articles to use', compareRun: 'Compare these two articles',
    compareQuestion: 'How did “{first}” and “{second}” differ during this period?',
    comparisonAnswer: 'Across {days} shared days, “{first}” had {a} views and “{second}” had {b}.',
    comparisonGap: 'No days had data for both articles. Each series is shown with its own coverage.',
    elapsed: 'Data retrieved', checkedAt: 'Titles verified',
    edition: 'Wikipedia language edition', editions: {en: 'English Wikipedia', tr: 'Turkish Wikipedia'},
    start: 'Start day', end: 'End day', window: 'UTC. Choose 2–90 days from July 1, 2015. Data for the most recent days can be delayed.',
    notice: 'Running sends the article title and date range to Wikimedia.',
    run: 'Research pageviews', running: 'Requesting Wikimedia data…', source: 'Wikimedia Analytics API',
    question: 'How many views did “{title}” receive in this period?',
    answer: 'The {days} reported days had {total} pageviews in total.',
    chart: 'Daily pageviews (UTC)', selectDay: 'Select a day on the chart', missing: 'No data returned for this day',
    peak: 'The highest daily count was {value}, first reported on {date}.',
    gaps: 'The source returned no data for {missing} of the {days} selected days.',
    limitations: 'A single reader can generate multiple pageviews. Pageviews do not indicate reader location, search interest, or opinions.',
    method: 'Traffic Wikimedia classifies as user, across all access types. The series is for the resolved article title. Separate counts of redirect titles are excluded.',
    resolved: 'Entered title: {title}', articleLink: 'Wikipedia article', dataLink: 'Wikimedia data source (JSON)',
    helpLink: 'Measurement definition and CC0 license', next: 'Research another article',
    errors: {dates: 'Select two valid dates.', order: 'The end day must be after the start day.',
      bounds: 'Choose dates within the supported window.', length: 'Choose at most 90 days.', title: 'Enter a valid exact article title.'},
  },
} as const;
