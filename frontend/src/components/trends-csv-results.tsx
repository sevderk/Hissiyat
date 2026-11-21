'use client';

import {useState} from 'react';
import {useFormatter, useLocale, useTranslations} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {TrendPlot} from '@/components/trend-plot';
import {compareInterest, summarizeInterest, type TrendsExport} from '@/lib/trends-csv';
import type {TrendPoint} from '@/lib/trends-research';
import styles from './topic-research.module.css';
import {ResearchInterpretationAI} from './research-interpretation';
import {ResearchInsights} from './research-insights';
import {ResearchRobustness} from './research-robustness';
import {ResearchResultLayout} from './research-result-layout';
import type {EvidencePackage} from '@/lib/research-interpretation';
import type {SeriesAnalysis, SeriesDecision} from '@/lib/series-analysis';
import {SeriesAnalysisPanel} from './series-analysis';

export function TrendsCsvResults({data, sha256, runId, evidence, analysis, saved, persisted = false}: {
  data: TrendsExport; sha256: string; runId: string; evidence: EvidencePackage[]; analysis?: SeriesAnalysis; saved?: SeriesDecision;
  persisted?: boolean;
}) {
  const t = useTranslations('TopicResearch.importedTrends');
  const r = useTranslations('ResultPresentation');
  const format = useFormatter();
  const locale = useLocale();
  const [active, setActive] = useState(0);
  const points = data.series[0].points;
  const date = (value: string, short = false) => format.dateTime(new Date(value + 'T00:00:00Z'),
    {month: 'short', day: 'numeric', ...(short ? {} : {year: 'numeric'}), timeZone: 'UTC'});
  const number = (value: number) => format.number(value, {maximumFractionDigits: 6});
  const regionFormatter = new Intl.DisplayNames(locale, {type: 'region'});
  const region = (value: string) => value === 'worldwide' ? t('worldwide') : regionFormatter.of(value) ?? value;
  const displayValue = ({value, status}: TrendPoint) => value === null
    ? t(status === 'suppressed' ? 'suppressed' : 'missing') : number(value);
  const comparison = compareInterest(data);
  const summaries = data.series.map(line => ({...line, summary: summarizeInterest(line.points)}));
  const primary = summaries.find(line => line.summary.observed >= 2) ?? summaries[0];
  const {first, last, peak, observed} = primary.summary;
  const regionLabels = data.series.map(line => region(line.region)).join(' / ');
  const tableStart = Math.max(0, Math.min(active - 3, points.length - 7));
  const matchedEvidence = summaries.map(line => {
    const id = `csv-ai-${line.region}`;
    const item = evidence.find(item => item.scope.source === 'google_trends_csv' && item.scope.geography === line.region
      && item.scope.query === data.term && item.scope.start_date === data.start && item.scope.end_date === data.end
      && item.source_reference === data.url && item.facts.some(fact => fact.metric === 'csv_origin' && fact.values.sha256 === sha256));
    return {id, item, supported: line.summary.observed >= 2};
  });
  const interpretation = matchedEvidence.flatMap(({id, item, supported}) => !persisted && item && supported
    ? [<ResearchInterpretationAI key={id} id={id} evidence={item} runId={runId} />] : []);

  return (
    <ResearchResultLayout className={styles.results} interpretation={interpretation.length ? interpretation : undefined}
      lead={{id: 'trends-import-result', question: r('trendQuestion', {term: data.term}),
      scope: r('trendScope', {regions: regionLabels, first: date(points[0].date), last: date(points.at(-1)!.date)}),
      badge: t('source'), answer: observed >= 2 && first && last && peak ? r('trendEndpoints', {
        region: region(primary.region), first: number(first.value), last: number(last.value), date: date(peak.date),
      }) : r(observed ? 'onePoint' : 'allZero')}}
      caution={<><p>{r('trendsLimit')}</p>
        {summaries.some(({points}) => points.some(point => point.value === null || point.value === 0)) &&
          <p>{r('trendsGaps')}</p>}
        {comparison && <p>{t('sharedScale')}</p>}
      </>}
      next={<Link className="entry-link" href="/research?question=interest">{r('trendsMore')}</Link>}
      details={<section id="trends-interpretation" aria-labelledby="trends-coverage-label">
        <h3 id="trends-coverage-label">{r('trendCompleteness')}</h3>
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
        <p>{t('requestedRange', {start: date(data.start), end: date(data.end)})}</p>
        <p>{t('actualRange', {start: date(points[0].date), end: date(points.at(-1)!.date), count: points.length})}</p>
        <p>{t(comparison ? 'sharedScale' : 'singleScale')}</p>
        <p>{t('limits')}</p><p>{t('separate')}</p><p>{t('provenanceNote')}</p>
        <p className={styles.trendsHash}>SHA-256 <code>{sha256}</code></p>
        <p><a className="entry-link" href={data.url} target="_blank" rel="noopener noreferrer">{t('original')}</a></p>
        {matchedEvidence.map(({item}) => item && <details className="product-disclosure" data-testid="previous-insights" key={item.package_id}>
          <summary>{locale === 'tr' ? 'Önceki R1 kontrolleri ve takip seçenekleri' : 'Earlier R1 checks and follow-up options'}</summary>
          <ResearchInsights runId={runId} evidence={item} data={data} allowModel={!persisted} />
        </details>)}
      </section>}>
      <section className={styles.panel} aria-labelledby="trends-import-chart">
        <h3 id="trends-import-chart">{t('chart')}</h3>
        <figure className="trend-figure">
          <figcaption>{t('measurement')}</figcaption>
          <TrendPlot points={points} comparison={data.series[1]?.points} activeIndex={active} ticks={[100, 50, 0]}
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
        <p role="status">{date(points[active].date)} · {data.series.map(line =>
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
      {analysis && <SeriesAnalysisPanel analysis={analysis} labels={data.series.map(line => region(line.region))} runId={runId} saved={saved} />}
      {matchedEvidence.map(({item}) => item && <ResearchRobustness key={item.package_id} runId={runId} evidence={item} data={data}
        allowModel={!persisted} />)}
    </ResearchResultLayout>
  );
}
