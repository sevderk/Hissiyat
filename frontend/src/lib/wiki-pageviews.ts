import type {TrendPoint} from './trends-research';

export type WikiPageviewScope = {
  source: 'wiki_pageviews'; edition: 'tr' | 'en'; title: string; start: string; end: string; second_title?: string | null;
  question?: string | null;
};

export type WikiEditActivity = {
  total_edits: number;
  active_days: number;
  peak_day: string | null;
  peak_edits: number;
  mean_daily_edits: number;
  peak_ratio: number;
  truncated: boolean;
  daily: {date: string; edits: number}[];
};

export type WikiPageviewResult = {
  source: 'wikimedia_analytics'; measurement: 'article_pageviews'; edition: WikiPageviewScope['edition'];
  requested_title: string; title: string; page_id: number; start: string; end: string;
  access: 'all-access'; agent: 'user'; article_url: string; api_url: string; points: TrendPoint[];
  summary: {total: number; observed_days: number; missing_days: number; peak_views: number; peak_day: string; peak_ties: number};
  edit_activity?: WikiEditActivity | null;
};
export type WikiArticle = Pick<WikiPageviewResult, 'title' | 'requested_title' | 'article_url' | 'page_id'> & {description?: string};
export type WikiField = 'title' | 'second_title';
export type WikiSelection = Partial<Record<WikiField, number>>;
export type WikiResolutionSlot = {field: WikiField; requested_title: string} & (
  {status: 'resolved'; article: WikiArticle}
  | {status: 'choice_required' | 'not_found'; reason: 'wiki_disambiguation' | 'wiki_article_missing' | 'wiki_article_unsupported';
    candidates?: WikiArticle[]}
);
export type WikiPreview = {articles: WikiArticle[]; slots: WikiResolutionSlot[]; resolved_at: string};
export type WikiComparison = {articles: WikiPageviewResult[]; resolved_at: string; collected_at: string};

const dayMillis = 86400000;
export const firstWikiDay = '2015-07-01';
export const lastWikiDay = () => new Date(Date.now() - 2 * dayMillis).toISOString().slice(0, 10);
export const normalizeWikiTitle = (title: string) => title.normalize('NFC').replaceAll('_', ' ').replace(/ +/g, ' ').replace(/^ | $/g, '');
export const validWikiTitle = (title: string) => Boolean(title && title !== '.' && title !== '..'
  && Array.from(title).length <= 200 && !/[#<>\[\]{}|\p{C}]|:\/\//u.test(title));

export function wikiSelectedArticles(preview: WikiPreview | null, selection: WikiSelection): WikiArticle[] {
  if (!preview) return [];
  const articles = preview.slots.map(slot => slot.status === 'resolved' ? slot.article :
    slot.status === 'choice_required' ? slot.candidates?.find(item => item.page_id === selection[slot.field]) : undefined);
  return articles.every((item): item is WikiArticle => item !== undefined) ? articles : [];
}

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
    title: 'Wikipedia’da sayfa ilgisi', intro: 'Bir Wikipedia maddesinin seçtiğiniz dönemdeki günlük görüntüleme sayısını inceleyin.',
    compareIntro: 'İki Wikipedia maddesinin aynı günlerdeki görüntülemelerini karşılaştırın.',
    questionField: 'Araştırma sorusu (isteğe bağlı)',
    followSingle: 'Aynı makalenin önceki dönemdeki görüntülemeleri nasıl değişti?',
    followComparison: 'İki makalenin görüntüleme farkı önceki dönemde de görüldü mü?',
    article: 'Wikipedia maddesi', articleHelp: 'Bir kişi adı, konu veya madde başlığı girin.',
    compare: 'İki makaleyi karşılaştır', second: 'İkinci Wikipedia maddesi', resolve: 'Maddeleri bul', resolveSingle: 'Maddeyi bul',
    matched: 'Kullanılacak makaleler', compareRun: 'Bu iki makaleyi karşılaştır',
    compareQuestion: '“{first}” ve “{second}” bu dönemde nasıl farklılaştı?',
    comparisonAnswer: 'Ortak {days} günde “{first}” {a}, “{second}” {b} görüntüleme aldı.',
    comparisonGap: 'Ortak kullanılabilir gün yok. Her seri kendi kapsamıyla gösteriliyor.',
    elapsed: 'Veri alındı', checkedAt: 'Başlıklar doğrulandı',
    edition: 'Wikipedia dil sürümü', editions: {en: 'İngilizce Wikipedia', tr: 'Türkçe Wikipedia'},
    start: 'Başlangıç günü', end: 'Bitiş günü', window: 'UTC. 1 Temmuz 2015’ten itibaren 2–90 gün seçin. Son iki gün için veri gecikebilir.',
    notice: 'Madde araması adı, görüntüleme araştırması ise seçilen maddeyi ve tarih aralığını Wikimedia’ya gönderir.',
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
      bounds: 'Tarihleri izin verilen aralıkta seçin.', length: 'En fazla 90 gün seçin.', title: 'Geçerli bir ad, konu veya madde başlığı girin.'},
    resolution: {
      wiki_disambiguation: 'Bu ad birden fazla konuya karşılık geliyor.',
      wiki_article_missing: 'Bu adla tam eşleşen bir madde bulunamadı.',
      wiki_article_unsupported: 'Girilen ad araştırılabilir bir Wikipedia maddesi göstermiyor.',
      choose: 'Araştırmak istediğiniz maddeyi seçin.',
      change: 'Adı ya da Wikipedia dilini değiştirip tekrar arayın.',
      identity: 'Bulunan madde',
      invalidChoice: 'Bu seçim artık geçerli değil. Maddeleri yeniden bulun.',
    },
  },
  en: {
    title: 'Wikipedia pageviews', intro: 'See how many daily views a Wikipedia article received in a period you choose.',
    compareIntro: 'Compare daily views for two Wikipedia articles on the same dates.',
    questionField: 'Research question (optional)',
    followSingle: 'How did views of this article change in the preceding period?',
    followComparison: 'Did the difference between the two articles also appear in the preceding period?',
    article: 'Wikipedia article', articleHelp: 'Enter a name, topic or article title.',
    compare: 'Compare two articles', second: 'Second Wikipedia article', resolve: 'Find articles', resolveSingle: 'Find article',
    matched: 'Articles to use', compareRun: 'Compare these two articles',
    compareQuestion: 'How did “{first}” and “{second}” differ during this period?',
    comparisonAnswer: 'Across {days} shared days, “{first}” had {a} views and “{second}” had {b}.',
    comparisonGap: 'No days had data for both articles. Each series is shown with its own coverage.',
    elapsed: 'Data retrieved', checkedAt: 'Titles verified',
    edition: 'Wikipedia language edition', editions: {en: 'English Wikipedia', tr: 'Turkish Wikipedia'},
    start: 'Start day', end: 'End day', window: 'UTC. Choose 2–90 days from July 1, 2015. Data for the most recent days can be delayed.',
    notice: 'Article search sends the name to Wikimedia. A pageview study sends the selected article and date range.',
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
      bounds: 'Choose dates within the supported window.', length: 'Choose at most 90 days.', title: 'Enter a valid name, topic or article title.'},
    resolution: {
      wiki_disambiguation: 'This name can refer to several topics.',
      wiki_article_missing: 'No article matches this name exactly.',
      wiki_article_unsupported: 'This name leads to a page outside the Wikipedia articles that can be studied.',
      choose: 'Choose the article you want to study.',
      change: 'Try a different name or Wikipedia language edition.',
      identity: 'Article found',
      invalidChoice: 'This selection has expired. Find the articles again.',
    },
  },
} as const;
