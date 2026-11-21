import type {ExploreDraft} from './research-workspace';
import type {WikiPageviewScope, WikiPageviewResult} from './wiki-pageviews';
import type {TrendPoint} from './trends-research';
import type {SeriesSummary} from './series-analysis';

export type CrossScope = {source: 'wiki_explore'; question: string; wiki: WikiPageviewScope; explore: ExploreDraft};
export type CrossResult = {
  wiki: WikiPageviewResult; explore: TrendPoint[]; paired_days: number; direction: 'same' | 'different' | null;
  directions: ('rising' | 'falling' | 'flat')[]; summaries: [SeriesSummary, SeriesSummary];
  resolved_at: string; collected_at: string; explore_ambiguous_zero: number;
};
export const crossCopy = {
  tr: {
    title: 'Arama ilgisi ve Wikipedia okumaları', intro: 'Bir arama terimi ve bir Wikipedia maddesini aynı tarihlerde inceleyin.',
    deterministic: 'Gözlemlere dayalı karşılaştırma',
    question: 'Araştırma sorusu', url: 'Özgün Google Trends Keşfet bağlantısı', file: 'Google Trends günlük CSV dosyası',
    preview: 'Maddenin kimliğini doğrula', confirm: 'Bu terim ile maddeyi birlikte incelemeyi onaylıyorum',
    run: 'İki kaynağı karşılaştır', index: 'Google Trends Keşfet · göreli ilgi (0–100)',
    views: 'Wikipedia · günlük sayfa görüntüleme', wikiUnknown: 'Wikipedia okuyucularının coğrafi konumu bilinmiyor.',
    limit: 'Arama ilgisi, arama sayısı veya kamuoyu ölçümü değildir. Görüntülemeler benzersiz kişileri göstermez. Birlikte değişim nedensellik kanıtı sağlamaz.',
    same: 'İlk ve son 7 günde iki kaynak aynı yönde değişti.',
    flatBoth: 'İlk ve son 7 günün ortalamaları iki kaynakta da aynı kaldı.',
    different: 'İlk ve son 7 günde kaynakların yönleri farklıydı.',
    unknown: 'Ortak uç haftalarda karşılaştırılabilir yön belirlenemedi.',
    coverage: 'İki kaynakta da kullanılabilir gün', available: 'Kullanılabilir gün', peak: 'En yüksek gözlem',
    windows: 'İlk ve son 7 günün ortalaması', delta: 'Değişim', pointUnit: 'endeks puanı', viewUnit: 'görüntüleme',
    spikes: 'Olağandışı günlük değişim', sustained: 'Son üç haftanın ortalama yönü',
    rising: 'artış', falling: 'azalış', flat: 'sabit', mixed: 'karışık', noWindow: 'Uç hafta karşılaştırması için yeterli kesintisiz veri yok.',
    follow: 'Yakın bir dönemde yönler yine benzer mi?', source: 'Kaynak sayfası', sha: 'CSV dosyasının SHA-256 özeti',
    method: 'UTC günleri aynı takvimde hizalanır. İlk ve son hafta eksiksiz olmalıdır. Son üç kesintisiz haftanın ortalamaları sırayla artarsa veya azalırsa değişim sürdürülen yön olarak işaretlenir. Büyük günlük sıçramalar ayrı gösterilir. Eksik ve bastırılmış değerler ile anlamı belirsiz CSV sıfırları hesaplara alınmaz.',
    dateHelp: 'Her iki kaynağın desteklediği, CSV aralığı içinde en fazla 90 gün seçin.',
    csvScope: 'Tek bölge ve günlük gözlem içeren bir Keşfet dosyası seçin. Seçilen tarih aralığı dosyanın kapsamı içinde olmalıdır.',
    zeros: 'Hesaplara alınmayan CSV sıfırı',
  },
  en: {
    title: 'Search interest and Wikipedia readership', intro: 'Study a search term and a Wikipedia article on the same dates.',
    deterministic: 'Observation-based comparison',
    question: 'Research question', url: 'Original Google Trends Explore link', file: 'Google Trends daily CSV file',
    preview: 'Verify article identity', confirm: 'I confirm that these are the term and article to study together',
    run: 'Compare the two sources', index: 'Google Trends Explore · relative interest (0–100)',
    views: 'Wikipedia · daily article pageviews', wikiUnknown: 'The geographic location of Wikipedia readers is unknown.',
    limit: 'Search interest is a relative index. Pageviews count page loads and may include repeated visits. Neither measures public opinion, and parallel movement provides no evidence of causation.',
    same: 'The two sources moved in the same direction between the first and last seven days.',
    flatBoth: 'The first and last seven-day means were equal within each source.',
    different: 'The sources moved in different directions between the first and last seven days.',
    unknown: 'Coverage in the first and last weeks did not support a shared directional comparison.',
    coverage: 'Usable days in both sources', available: 'Usable days', peak: 'Highest observation',
    windows: 'Mean for the first and last seven days', delta: 'Change', pointUnit: 'index points', viewUnit: 'pageviews',
    spikes: 'Unusual day-to-day changes', sustained: 'Direction across the last three weekly means',
    rising: 'rising', falling: 'falling', flat: 'flat', mixed: 'mixed', noWindow: 'The comparison requires two complete seven-day windows.',
    follow: 'Do the directions remain similar in a nearby period?', source: 'Source page', sha: 'CSV file SHA-256',
    method: 'An identical UTC calendar aligns both series. The first and last weeks must be complete. Three successive weekly means moving in the same direction indicate a sustained pattern. Large daily changes are shown separately. Calculations exclude missing values, suppressed values and ambiguous Explore zeros.',
    dateHelp: 'Choose up to 90 days within the CSV scope and supported by both sources.',
    csvScope: 'Use an Explore file with daily values for one region. The selected dates must fall within the file scope.',
    zeros: 'Explore zeros excluded from calculations',
  },
} as const;
