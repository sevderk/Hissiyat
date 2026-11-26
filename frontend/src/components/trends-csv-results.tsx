'use client';

import {useState} from 'react';
import {useFormatter, useLocale, useTranslations} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {TrendPlot} from '@/components/trend-plot';
import {compareInterest, summarizeInterest, type ExploreReferenceKind, type TrendsExport} from '@/lib/trends-csv';
import type {TrendPoint} from '@/lib/trends-research';
import styles from './topic-research.module.css';
import {ResearchInsights} from './research-insights';
import {ResearchRobustness} from './research-robustness';
import {ResearchResultLayout, ResultMetrics} from './research-result-layout';
import type {EvidencePackage} from '@/lib/research-interpretation';
import type {SeriesAnalysis} from '@/lib/series-analysis';
import {SeriesAnalysisPanel} from './series-analysis';
import {EventAnalystPanel} from './event-analyst';

export function ExploreReferenceDetails({url, kind}: {url: string | null; kind?: ExploreReferenceKind}) {
  const turkish = useLocale() === 'tr';
  if (!url || kind === 'csv_only') return <p>{turkish
    ? 'Yalnızca CSV kullanıldı. Özgün Keşfet bağlantısı kaydedilmedi.'
    : 'CSV-only analysis. The original Explore link was not recorded.'}</p>;
  const copy = kind === 'relative' ? {
    label: turkish ? 'Göreli Keşfet bağlantısı' : 'Relative Explore link',
    note: turkish ? 'Bağlantının göreli kapsamı dosyayla uyumlu. Dışa aktarımın tam zamanı doğrulanmadı ve bağlantının gösterdiği dönem zamanla değişir.'
      : 'The link describes a compatible relative scope. The exact export time was not verified, and the link’s date range moves over time.',
  } : kind === 'reconstructed' ? {
    label: turkish ? 'Yeniden oluşturulan Keşfet bağlantısı' : 'Reconstructed Explore reference',
    note: turkish ? 'Bu eski kayıttaki bağlantı dosya kapsamından oluşturuldu. Özgün indirme bağlantısını ve değerleri doğrulamaz.'
      : 'This earlier record contains a link reconstructed from the file’s scope. It cannot verify the original download link or values.',
  } : {
    label: turkish ? 'Sağlanan Keşfet bağlantısı' : 'Provided Explore link',
    note: turkish ? 'Bağlantının kapsamı yüklenen dosyanın üstverisiyle eşleşiyor. Bu eşleşme, indirmeyi veya değerleri Google üzerinden doğrulamaz.'
      : 'The link scope matches the uploaded file’s metadata. This does not authenticate the download or values with Google.',
  };
  return <><p>{copy.note}</p><p><a className="entry-link" href={url} target="_blank" rel="noopener noreferrer">{copy.label}</a></p></>;
}

export function TrendsCsvResults({data, sha256, runId, evidence, analysis, question,
  geographySource = 'file', referenceKind}: {
  data: TrendsExport; sha256: string; runId: string; evidence: EvidencePackage[]; analysis?: SeriesAnalysis;
  question?: string | null;
  geographySource?: 'file' | 'owner_confirmed'; referenceKind?: ExploreReferenceKind;
}) {
  const t = useTranslations('TopicResearch.importedTrends');
  const r = useTranslations('ResultPresentation');
  const format = useFormatter();
  const locale = useLocale();
  const turkish = locale === 'tr';
  const [cursor, setActive] = useState<number>();
  const [trigger, setTrigger] = useState<{date: string; seriesLabel?: string; nonce: number} | null>(null);
  const points = data.series[0].points;
  const date = (value: string, short = false) => {
    const time = value.includes('T');
    return format.dateTime(new Date(time ? value : value + 'T00:00:00Z'), {month: 'short', day: 'numeric',
      ...(short ? {} : {year: 'numeric'}), ...(time ? {hour: '2-digit', minute: '2-digit', hourCycle: 'h23'} : {}), timeZone: 'UTC'});
  };
  const number = (value: number) => format.number(value, {maximumFractionDigits: 6});
  const regionFormatter = new Intl.DisplayNames(locale, {type: 'region'});
  const region = (value: string) => value === 'worldwide' ? t('worldwide') : regionFormatter.of(value) ?? value;
  const displayValue = ({value, status}: TrendPoint) => value === null
    ? t(status === 'suppressed' ? 'suppressed' : 'missing')
    : value === 0 ? (locale === 'tr' ? '0 (anlamı belirsiz)' : '0 (ambiguous)') : number(value);
  const comparison = compareInterest(data);
  const summaries = data.series.map(line => ({...line, summary: summarizeInterest(line.points)}));
  const primary = summaries.find(line => line.summary.observed >= 2) ?? summaries[0];
  const {peak, observed} = primary.summary;
  const active = cursor ?? Math.max(0, points.findIndex(point => point.date === peak?.date));
  const regionLabels = data.series.map(line => region(line.region)).join(' / ');
  const interval = data.interval === 'subdaily' ? (turkish ? 'Gün içi' : 'Intraday') : t(data.interval);
  const tableStart = Math.max(0, Math.min(active - 3, points.length - 7));
  const matchedEvidence = summaries.map(line => {
    const id = `csv-ai-${line.region}`;
    const item = evidence.find(item => item.scope.source === 'google_trends_csv' && item.scope.geography === line.region
      && item.scope.query === data.term && item.scope.start_date === data.start && item.scope.end_date === data.end
      && item.source_reference === data.url && item.facts.some(fact => fact.metric === 'csv_origin' && fact.values.sha256 === sha256));
    return {id, item};
  });
  const peakOnDate = peak && (turkish
    ? `${region(primary.region)} için göreli arama ilgisi ${date(peak.date)} tarihinde ${number(peak.value)} puana ulaştı.`
    : `Relative search interest for ${region(primary.region)} reached ${number(peak.value)} on ${date(peak.date)}.`);

  return (
    <ResearchResultLayout className={`${styles.results} measured-result`}
      lead={{id: 'trends-import-result', question: question || r('trendQuestion', {term: data.term}),
      scope: r('trendScope', {regions: regionLabels, first: date(points[0].date), last: date(points.at(-1)!.date)}),
      badge: t('source'), answer: observed >= 2 && peak?.value && peakOnDate ? peakOnDate : observed > 1
        ? (turkish ? 'Bu dosyada sıfırdan büyük bir endeks değeri görünmüyor.' : 'No index value above zero appears in this export.')
        : r(observed ? 'onePoint' : 'allZero')}}
      measurementNote={<p>{turkish ? 'Bu dosyanın 0–100 puanı göreli arama ilgisini gösterir. Arama sayısı ve değişimin nedeni ölçülmez.'
        : 'This export’s 0–100 index measures relative search interest. It does not measure search counts or explain why interest changed.'}</p>}
      next={<><p>{observed >= 2 && peak?.value
        ? (turkish ? 'Zirvenin çevresindeki döneme odaklanan bir Keşfet dosyasıyla hareketin ne zaman başladığını inceleyin.'
          : 'Use an Explore export around the peak to see when the movement started.')
        : (turkish ? 'Zaman içindeki değişimi incelemek için sayısal değer içeren başka bir Keşfet dosyası yükleyin.'
          : 'Import another Explore export with numeric values to examine change over time.')}</p>
        <Link className="entry-link" href="/research?preset=explore">{r('trendsMore')}</Link></>}
      statistics={<>
        <h3>{r('trendCompleteness')}</h3>
        {summaries.map(({region: code, summary}) => <p key={code}>
          {summaries.length > 1 && <strong>{region(code)} · </strong>}
          {r('trendCoverage', {observed: summary.observed, total: points.length, missing: summary.missing, suppressed: summary.suppressed})}
        </p>)}
        {comparison && <p>{comparison.aligned ? t('compare', {...comparison, first: region(data.series[0].region),
          second: region(data.series[1].region), total: points.length}) : t('noComparison')}</p>}
        {summaries.map(({region: code, summary}) => <div key={code}>
          {summaries.length > 1 && <h4>{region(code)}</h4>}
          {summary.peak && summary.trough ? <>
            <p>{t('extremes', {peak: number(summary.peak.value), peakDate: date(summary.peak.date), peaks: summary.peak.periods,
              trough: number(summary.trough.value), troughDate: date(summary.trough.date), troughs: summary.trough.periods})}</p>
            {summary.first && summary.last && summary.change !== null && <p>{t(
              summary.change > 0 ? 'increase' : summary.change < 0 ? 'decrease' : 'unchanged',
              {from: number(summary.first.value), fromDate: date(summary.first.date), to: number(summary.last.value),
                toDate: date(summary.last.date), delta: number(Math.abs(summary.change))})}</p>}
          </> : <p>{t('noObserved')}</p>}
        </div>)}
        {analysis && <SeriesAnalysisPanel analysis={analysis} labels={data.series.map(line => region(line.region))} />}
        {matchedEvidence.map(({item}) => item && <details className="product-disclosure" data-testid="previous-insights" key={item.package_id}>
          <summary>{locale === 'tr' ? 'Önceki R1 kontrolleri ve takip seçenekleri' : 'Earlier R1 checks and follow-up options'}</summary>
          <ResearchInsights runId={runId} evidence={item} data={data} />
        </details>)}
        {matchedEvidence.map(({item}) => item && <ResearchRobustness key={item.package_id} runId={runId} evidence={item} data={data} />)}
      </>}
      details={<section id="trends-interpretation">
        {referenceKind === 'original' && <p>{t('requestedRange', {start: date(data.start), end: date(data.end)})}</p>}
        <p>{t('actualRange', {start: date(points[0].date), end: date(points.at(-1)!.date), count: points.length})}</p>
        {geographySource === 'owner_confirmed' && <p>{turkish
          ? 'Coğrafya ve ölçek dosyayı yükleyen kişinin beyanına dayanıyor. CSV başlığında coğrafya bilgisi yok.'
          : 'Geography and scale are based on the uploader’s confirmation. The CSV header does not identify the geography.'}</p>}
        {summaries.some(({points}) => points.some(point => point.value === null || point.value === 0)) && <p>{r('trendsGaps')}</p>}
        <p>{t(comparison ? 'sharedScale' : 'singleScale')}</p>
        <p>{t('limits')}</p><p>{t('separate')}</p>
        <ExploreReferenceDetails url={data.url} kind={referenceKind} />
        <p className={styles.trendsHash}>SHA-256 <code>{sha256}</code></p>
      </section>}>
      <ResultMetrics items={[
        {label: turkish ? 'Dosyadaki arama terimi' : 'Search term in the file', value: data.term},
        ...(peak?.value ? [{label: turkish ? 'En yüksek göreli ilgi' : 'Highest relative interest',
          value: `${number(peak.value)} / 100`, note: summaries.length > 1 ? region(primary.region) : undefined}] : []),
        ...(peak?.value && peak.periods > 1 ? [{label: turkish ? 'Zirvenin tekrarlandığı dönem' : 'Periods tied for the peak',
          value: number(peak.periods)}] : []),
      ]} />
      <section className={styles.panel} aria-labelledby="trends-import-chart">
        <h3 id="trends-import-chart">{t('chart')}</h3>
        <figure className="trend-figure">
          <figcaption>{t('measurement')} · {interval}</figcaption>
          <TrendPlot points={points} comparison={data.series[1]?.points} activeIndex={active} onSelect={setActive} ticks={[100, 50, 0]}
            anomalies={analysis?.anomalies}
            onAnomalyClick={(anomaly, idx) => {
              setActive(idx);
              setTrigger(prev => ({date: anomaly.date, seriesLabel: anomaly.series_label, nonce: (prev?.nonce ?? 0) + 1}));
            }}
            chartLabel={t('chartLabel', {regions: data.series.map(({region: code}) => region(code)).join(' / ')})}
            formatDate={value => date(value, true)} formatValue={number} />
          <ul className="trend-legend">
            {data.series.map(({region: code}, index) => <li key={code}>
              <i className={index ? 'legend-comparison' : 'legend-observed'} aria-hidden="true" />
              {region(code)}
            </li>)}
            <li><i className="legend-missing" aria-hidden="true" />{t('missing')}</li>
            <li><i className="legend-suppressed" aria-hidden="true" />{t('suppressed')}</li>
          </ul>
        </figure>
        {points.length > 1 && <label className={styles.field}>{t('selectPeriod')}
          <input type="range" min={0} max={points.length - 1} step={1} value={active}
            aria-valuetext={date(points[active].date)} onChange={event => setActive(event.target.valueAsNumber)} />
        </label>}
        <p className="result-chart-selection" role="status">{date(points[active].date)} · {data.series.map(line =>
          `${region(line.region)} ${displayValue(line.points[active])}`).join(' · ')}</p>
        <details className="product-disclosure"><summary>{r('readValues')}</summary><table className={styles.trendsTable}>
          <caption>{t('table')}</caption>
          <thead><tr><th scope="col">{t('period')}</th>{data.series.map(line =>
            <th key={line.region} scope="col">{region(line.region)}</th>)}</tr></thead>
          <tbody>{points.slice(tableStart, tableStart + 7).map((point, offset) => (
            <tr key={point.date} data-selected={offset + tableStart === active || undefined}>
              <th scope="row"><time dateTime={point.date}>{date(point.date)}</time></th>
              {data.series.map(line => <td key={line.region}>{displayValue(line.points[tableStart + offset])}</td>)}
            </tr>
          ))}</tbody>
        </table></details>
      </section>
      <EventAnalystPanel
        runId={runId}
        activeDate={points[active].date}
        onSelectDate={iso => {
          const idx = points.findIndex(p => p.date.slice(0, 10) === iso);
          if (idx >= 0) setActive(idx);
        }}
        anomalies={analysis?.anomalies}
        divergences={analysis?.divergences}
        peakLag={analysis?.peak_lag}
        triggerDate={trigger}
      />
    </ResearchResultLayout>
  );
}
