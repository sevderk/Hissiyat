'use client';

import {useLocale} from 'next-intl';
import type {SeriesAnalysis} from '@/lib/series-analysis';

const copy = {
  tr: {
    title: 'Dönem analizi', measured: 'Doğrulanmış gözlem', mean: 'Ortalama', median: 'Medyan',
    total: 'Toplam', peak: 'Zirve', trough: 'En düşük', used: 'Kullanılan / seçilen dönem',
    start: 'İlk 7 gün', end: 'Son 7 gün', delta: 'Ortalama farkı', percent: 'Göreli değişim',
    zero: 'İlk pencerenin ortalaması sıfır. Yüzde değişimi tanımsız.',
    unavailable: {cadence: '7 günlük karşılaştırma için günlük seri gerekir.', short: 'Çakışmayan pencereler için en az 14 gün gerekir.',
      gaps: 'İlk veya son 7 günün tamamında kullanılabilir gözlem yok.'},
    unusual: 'Olağandışı günlük değişimler', threshold: 'Ardışık kullanılabilir günlerin mutlak farkı için eşik',
    sustained: 'Son üç tam haftanın ortalamaları', rising: 'Ardışık artış', falling: 'Ardışık düşüş', mixed: 'Tek yönlü hareket yok',
    aligned: 'Ortak kullanılabilir dönemler', alignedDelta: 'İlk seri eksi ikinci seri', absolute: 'Mutlak toplam fark', gaps: 'Eksik veya kapsam dışı dönemler',
    index: 'endeks puanı', trendsIndex: 'arama ilgisi endeksi', views: 'görüntüleme',
  },
  en: {
    title: 'Period analysis', measured: 'Verified observation', mean: 'Mean', median: 'Median',
    total: 'Total', peak: 'Peak', trough: 'Lowest', used: 'Used / selected periods',
    start: 'First 7 days', end: 'Last 7 days', delta: 'Mean difference', percent: 'Relative change',
    zero: 'The first window mean is zero. Percent change is undefined.',
    unavailable: {cadence: 'Seven-day comparisons require daily data.', short: 'Non-overlapping windows require at least 14 days.',
      gaps: 'The first or last seven days lack complete usable observations.'},
    unusual: 'Unusually large daily changes', threshold: 'Absolute-change threshold for consecutive usable days',
    sustained: 'Means of the last three complete weeks', rising: 'Consecutive increases', falling: 'Consecutive decreases', mixed: 'No consistent direction',
    aligned: 'Periods usable for both series', alignedDelta: 'First series minus second series', absolute: 'Absolute difference in totals', gaps: 'Missing or excluded periods',
    index: 'index points', trendsIndex: 'search-interest index', views: 'pageviews',
  },
};

export function SeriesAnalysisPanel({analysis, labels}: {
  analysis: SeriesAnalysis; labels: string[];
}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const t = copy[language];
  const number = new Intl.NumberFormat(language, {maximumFractionDigits: 2});
  const format = (value: number | null) => value === null ? '—' : number.format(value);
  const unit = analysis.unit === 'pageviews' ? t.views : analysis.unit === 'trends_api_index' ? t.trendsIndex : t.index;
  const date = new Intl.DateTimeFormat(language, {dateStyle: 'medium', timeZone: 'UTC'});
  const day = (value: string) => date.format(new Date(value));
  return <section className="product-result-card" aria-label={t.title} data-testid="measured-series-analysis">
    <h3>{t.title}</h3>
    <p className="entry-meta">{t.measured} · {unit}</p>
    {analysis.series.map((item, index) => <section key={index}>
      {labels[index] && <h4>{labels[index]}</h4>}
      <p>{t.used} {item.used}/{item.slots}{item.excluded > 0 && ` · ${t.gaps} ${item.excluded}`}</p>
      <p>{item.total !== null && `${t.total} ${format(item.total)} · `}{t.mean} {format(item.mean)} · {t.median} {format(item.median)}</p>
      {item.peak && item.trough && <p>{t.peak} {format(item.peak.value)} ({day(item.peak.date)}) · {t.trough} {format(item.trough.value)} ({day(item.trough.date)})</p>}
      {item.windows ? <div data-testid="measured-window-comparison">
        <p>{t.start} ({day(item.windows.first.start)} – {day(item.windows.first.end)}) {format(item.windows.first.mean)} · {t.end} ({day(item.windows.last.start)} – {day(item.windows.last.end)}) {format(item.windows.last.mean)} · {t.delta} {format(item.windows.difference)} {unit}
          {item.windows.relative_percent !== null && ` · ${t.percent} ${format(item.windows.relative_percent)}%`}</p>
        {analysis.unit === 'pageviews' && item.windows.first.mean === 0 && <p>{t.zero}</p>}
      </div> : item.window_unavailable && <p>{t.unavailable[item.window_unavailable]}</p>}
      {item.sustained && <p>{t.sustained} {item.sustained.weeks.map(week => format(week.mean)).join(' → ')} · {t[item.sustained.direction]}</p>}
      {item.daily_threshold !== null && <details className="product-disclosure">
        <summary>{t.unusual} · {item.unusual_count}</summary>
        <p>{t.threshold} ≥ {format(item.daily_threshold)} {unit}</p>
        {item.unusual.map(change => <p key={change.to}>{day(change.from)} → {day(change.to)} · {format(change.difference)} {unit}</p>)}
      </details>}
    </section>)}
    {analysis.aligned && <p><strong>{t.aligned} {analysis.aligned.days}</strong> · {t.alignedDelta} · {t.mean} {format(analysis.aligned.mean_difference)} {unit}
      {analysis.aligned.total_difference !== null && ` · ${t.total} ${format(analysis.aligned.total_difference)} ${unit} · ${t.absolute} ${format(Math.abs(analysis.aligned.total_difference))} ${unit}`}</p>}
  </section>;
}
