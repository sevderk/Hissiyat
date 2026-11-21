'use client';

import {useState} from 'react';
import {useLocale} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {TrendPlot} from './trend-plot';
import {ResearchResultLayout} from './research-result-layout';
import {followUpMode, graphMode, type TrendsStudyResult, type TrendsStudyScope} from '@/lib/trends-study';
import {trendsStudyCopy} from '@/lib/trends-study-copy';
import {workspaceCopy} from '@/lib/research-workspace';

const methods = {
  series: 'getGraph', historical_daily_interest: 'getGraph', comparison: 'getGraphAverages', geography: 'regions().list',
  top_queries: 'getTopQueries', rising_queries: 'getRisingQueries', top_topics: 'getTopTopics',
  rising_topics: 'getRisingTopics', historical_trending_searches: null,
};

export function TrendsStudyResultView({scope, data}: {scope: TrendsStudyScope; data: TrendsStudyResult}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = trendsStudyCopy[locale];
  const [active, setActive] = useState(0);
  const chart = 'points' in data ? data : null;
  const table = 'rows' in data ? data : null;
  const numeric = (value: number) => new Intl.NumberFormat(locale).format(value);
  const formatDate = (value: string, short = false) => new Intl.DateTimeFormat(locale, {
    month: 'short', day: 'numeric', ...(short ? {} : {year: 'numeric'}), timeZone: 'UTC',
  }).format(new Date(value + 'T00:00:00Z'));
  const fill = (template: string, key: string, value: string) => template.replace('{' + key + '}', () => value);
  const ranking = scope.mode === 'historical_trending_searches';
  const followUp = followUpMode[scope.mode];
  const label = (key: string, index: number) => {
    if (scope.mode === 'comparison') return key;
    if (scope.mode === 'geography') return copy.area + ' ' + numeric(index + 1);
    if (scope.mode === 'top_topics' || scope.mode === 'rising_topics') return copy.fictionalTopic + ' · SIM-' + (index + 1);
    return (ranking ? copy.fictionalDaily : copy.fictionalQuery) + ' ' + numeric(index + 1);
  };
  if (data.source !== 'fictional_trends_study' || data.version !== 'trends_study_fixture_v1' || data.method !== methods[scope.mode]
      || graphMode(scope.mode) !== Boolean(chart) || (chart && !chart.points.length) || (table && !table.rows.length)) {
    return <p className="study-error" role="alert">{workspaceCopy[locale].errors.invalid_response}</p>;
  }
  const peak = chart?.points.reduce<(typeof chart.points)[number] | null>((top, point) =>
    point.value !== null && (top === null || point.value > top.value!) ? point : top, null);
  const first = table?.rows[0];
  const selected = chart?.points[active];
  const region = scope.geography && new Intl.DisplayNames(locale, {type: 'region'}).of(scope.geography);
  const range = scope.day ? formatDate(scope.day) : scope.start_month && scope.end_month ? scope.start_month + ' – ' + scope.end_month : '';
  const answer = chart ? chart.points.length < 2 || !peak ? copy.one : fill(copy.peak, 'date', formatDate(peak.date))
    : first ? fill(first.status === 'breakout' ? copy.risingLead : table?.measurement === 'fictional_rank' ? copy.firstRank : copy.highest,
      'label', label(first.key, 0)) : copy.scopeErrors.invalid_input;
  return <ResearchResultLayout lead={{id: 't1-study-result', question: copy.modes[scope.mode], answer, badge: copy.fiction,
    scope: [scope.terms.join(' · '), region, range].filter(Boolean).join(' · ')}}
    caution={<><p>{copy.fictionLimit}</p>
      {ranking && <p>{copy.rankLimit}</p>}
      {scope.mode === 'comparison' && <p>{copy.sharedLimit}</p>}
      {scope.mode === 'geography' && <p>{copy.unknownRegion}</p>}
    </>}
    next={<Link className="entry-link" href={`/research?question=interest&mode=${followUp}#trends-workbench`}>
      {copy.modes[followUp]}
    </Link>}
    details={<>
      <p>{copy.methods} · {data.method ? <code>{data.method}</code> : copy.noMethod}</p>
      <p>{copy.version} · <code>{data.version}</code></p>
      {scope.property && <p>{copy.property} · {copy.channels[scope.property]}</p>}
      {scope.category && <p>{copy.category} · <code>{scope.category}</code></p>}
      {!chart && !ranking && <p>{copy.defaultScope}</p>}
    </>}>
    <p className="t1-ai-status">{copy.unavailableAi}</p>
    {chart && <figure className="product-result-card t1-result-chart">
      <figcaption>{copy.indexUnit}</figcaption>
      <TrendPlot points={chart.points} activeIndex={active} ticks={[100, 50, 0]}
        chartLabel={copy.modes[scope.mode]} formatDate={value => formatDate(value, true)} formatValue={numeric} />
      {chart.points.length > 1 && <label htmlFor="t1-period">{copy.graphValue}
        <input id="t1-period" type="range" min={0} max={chart.points.length - 1} value={active}
          aria-valuetext={selected && formatDate(selected.date)} onChange={event => setActive(event.target.valueAsNumber)} />
      </label>}
      {selected && <p role="status">{formatDate(selected.date)} · {selected.value === null ? copy.noValue : numeric(selected.value)}</p>}
      {chart.points.some(point => point.status === 'missing') && <p>{copy.gap}</p>}
    </figure>}
    {table && <section className="product-result-card" aria-label={copy.modes[scope.mode]}>
      <h3>{table.measurement === 'fictional_growth' ? copy.fictionGrowth : table.measurement === 'fictional_rank' ? copy.fictionRanks : copy.fictionScale}</h3>
      <ol className="result-bars">{table.rows.map((item, index) => <li key={item.key}>
        <span>{label(item.key, index)}</span>
        <strong>{item.status === 'breakout' ? copy.breakout : table.measurement === 'fictional_growth'
          ? new Intl.NumberFormat(locale, {style: 'percent'}).format(item.value / 100) : numeric(item.value)}</strong>
        {item.status === 'value' && table.measurement === 'fictional_index' &&
          <meter min={0} max={100} value={item.value} aria-hidden="true" />}
      </li>)}</ol>
    </section>}
  </ResearchResultLayout>;
}
