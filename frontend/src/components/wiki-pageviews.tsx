'use client';

import {useRef, useState} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {firstWikiDay, lastWikiDay, matchesWikiResult, normalizeWikiTitle, wikiCopy, wikiWindowError,
  type WikiPageviewScope, type WikiPageviewResult, type WikiPreview, type WikiComparison} from '@/lib/wiki-pageviews';
import {workspaceCopy, workspaceMessage, workspaceRequest, type Draft, type Run} from '@/lib/research-workspace';
import type {SeriesAnalysis, SeriesDecision} from '@/lib/series-analysis';
import type {JourneyScope} from '@/lib/research-journey-scope';
import {ResearchResultLayout} from './research-result-layout';
import {SeriesAnalysisPanel} from './series-analysis';
import {TrendPlot} from './trend-plot';

const fill = (template: string, values: Record<string, string>) =>
  template.replace(/\{([a-z]+)\}/g, (match, key: string) => values[key] ?? match);

export function WikiPageviewsForm({initial, journey, comparison, active = true}: {
  initial?: Draft; journey?: JourneyScope; comparison?: boolean; active?: boolean;
}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = wikiCopy[language];
  const router = useRouter();
  const saved = initial?.scope?.source === 'wiki_pageviews' ? initial.scope : null;
  const [draft, setDraft] = useState(initial);
  const [localTitle, setTitle] = useState(saved?.title ?? '');
  const [localCompare, setCompare] = useState(Boolean(saved?.second_title));
  const compare = comparison ?? localCompare;
  const [localSecond, setSecond] = useState(saved?.second_title ?? '');
  const [previewState, setPreview] = useState<{scopeKey: string; data: WikiPreview} | null>(null);
  const [localEdition, setEdition] = useState<WikiPageviewScope['edition']>(saved?.edition ?? language);
  const [localStart, setStart] = useState(saved?.start ?? '');
  const [localEnd, setEnd] = useState(saved?.end ?? '');
  const [localQuestion, setQuestion] = useState(saved?.question ?? '');
  const [issue, setIssue] = useState<{scopeKey: string; message: string} | null>(null);
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const latest = lastWikiDay();
  const title = journey?.article ?? localTitle;
  const edition = journey?.edition ?? localEdition;
  const second = journey?.secondArticle ?? localSecond;
  const start = journey?.start ?? localStart;
  const end = journey?.end ?? localEnd;
  const question = (journey?.question ?? localQuestion).trim();
  const scopeKey = JSON.stringify([title, edition, compare, second, start, end, question]);
  const preview = previewState?.scopeKey === scopeKey ? previewState.data : null;
  const error = issue?.scopeKey === scopeKey ? issue.message : '';
  function setError(message: string) {setIssue(message ? {scopeKey, message} : null);}
  function changed() {setError(''); setPreview(null);}
  function changeArticle(nextTitle: string, nextEdition: WikiPageviewScope['edition']) {
    if (journey) journey.setArticle(nextTitle, nextEdition);
    else {setTitle(nextTitle); setEdition(nextEdition);}
    changed();
  }
  function changeDate(bound: 'start' | 'end', value: string) {
    if (journey) journey.setDates(bound === 'start' ? value : start, bound === 'end' ? value : end);
    else if (bound === 'start') setStart(value);
    else setEnd(value);
    changed();
  }

  async function submit() {
    if (running.current || !active) return;
    if (journey && !question) {setError(copy.questionRequired); return;}
    const normalized = normalizeWikiTitle(title);
    const secondTitle = normalizeWikiTitle(second);
    const validTitle = (value: string) => value && value !== '.' && value !== '..' && !/[#<>\[\]{}|\p{C}]|:\/\//u.test(value);
    const invalid = !validTitle(normalized) || (compare && !validTitle(secondTitle))
      ? 'title' : wikiWindowError(start, end, latest);
    if (invalid) {setError(copy.errors[invalid]); return;}
    if (compare && normalized === secondTitle) {setError(workspaceCopy[language].errors.same_wiki_article); return;}
    setError('');
    running.current = true;
    setBusy(true);
    try {
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'wiki_pageviews'}});
      setDraft(current);
      const scope: WikiPageviewScope = {source: 'wiki_pageviews', title: normalized, edition, start, end,
        second_title: compare ? secondTitle : null, ...(question && {question})};
      const updated = await workspaceRequest<Draft>('drafts/' + current.id, {method: 'PATCH', data: {version: current.version, scope}});
      setDraft(updated);
      if (compare && !preview) {
        const data = await workspaceRequest<WikiPreview>('drafts/' + updated.id + '/wiki-preview',
          {method: 'POST', data: {version: updated.version}, signal: AbortSignal.timeout(30000)});
        setPreview({scopeKey, data});
        return;
      }
      const run = await workspaceRequest<Run>('runs', {method: 'POST',
        data: {draft_id: updated.id, version: updated.version, permission: true}});
      router.push('/results/' + run.id);
    } catch (failure) {
      const code = failure instanceof Error ? failure.message : 'backend_unavailable';
      if (code === 'not_found') setDraft(undefined);
      if (code === 'not_found' || code === 'draft_changed' || code === 'wiki_preview_required') setPreview(null);
      setError(workspaceMessage(workspaceCopy[language], code));
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  return <section id="wiki-pageviews" aria-labelledby="wiki-research-heading">
    <header className="entry-title"><h2 id="wiki-research-heading">{compare ? copy.compare : copy.title}</h2><p>{copy.intro}</p></header>
    <form className="study-form" noValidate onSubmit={event => {event.preventDefault(); void submit();}}>
      <fieldset disabled={busy}>
        {!journey && <label htmlFor="wiki-question">{copy.questionField}
          <input id="wiki-question" value={localQuestion} maxLength={240} onChange={event => {setQuestion(event.target.value); changed();}} />
        </label>}
        {comparison === undefined && <label className="study-consent"><input id="wiki-compare" type="checkbox" checked={compare}
          onChange={event => {setCompare(event.target.checked); changed();}} />{copy.compare}</label>}
        <label htmlFor="wiki-title">{copy.article}</label>
        <input id="wiki-title" value={title} maxLength={200} required aria-describedby="wiki-title-help"
          onChange={event => changeArticle(event.target.value, edition)} />
        {compare && <><label htmlFor="wiki-second">{copy.second}</label>
          <input id="wiki-second" value={second} maxLength={200} required
            onChange={event => {
              if (journey) journey.setSecondArticle(event.target.value);
              else setSecond(event.target.value);
              changed();
            }} /></>}
        <p id="wiki-title-help">{copy.articleHelp}</p>
        <label htmlFor="wiki-edition">{copy.edition}</label>
        <select id="wiki-edition" value={edition} onChange={event => changeArticle(title, event.target.value as WikiPageviewScope['edition'])}>
          <option value="tr">{copy.editions.tr}</option><option value="en">{copy.editions.en}</option>
        </select>
        <div className="study-months">
          <label>{copy.start}<input id="wiki-start" type="date" required value={start} min={firstWikiDay} max={latest}
            aria-describedby="wiki-window" onChange={event => changeDate('start', event.target.value)} /></label>
          <label>{copy.end}<input id="wiki-end" type="date" required value={end} min={start || firstWikiDay} max={latest}
            aria-describedby="wiki-window" onChange={event => changeDate('end', event.target.value)} /></label>
        </div>
        <p id="wiki-window">{copy.window}</p>
        <p className="entry-boundary">{copy.notice}</p>
        {preview && <div className="entry-note" data-testid="wiki-confirmed-articles">
          <strong>{copy.matched}</strong>
          <ol>{preview.articles.map(item => <li key={item.page_id}>{item.title}
            {item.requested_title !== item.title && ` (${fill(copy.resolved, {title: item.requested_title})})`}</li>)}</ol>
        </div>}
        <button className="entry-action" type="submit">{compare ? preview ? copy.compareRun : copy.resolve : copy.run}</button>
      </fieldset>
      {busy && <p role="status">{copy.running}</p>}
      {error && <p className="study-error" role="alert">{error}</p>}
    </form>
  </section>;
}

export function WikiPageviewsResult({scope, data, analysis, runId, saved}: {
  scope: WikiPageviewScope; data: WikiPageviewResult; analysis?: SeriesAnalysis; runId: string; saved?: SeriesDecision;
}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = wikiCopy[language];
  const [active, setActive] = useState(0);
  if (!matchesWikiResult(scope, data)) return <p className="study-error" role="alert">{workspaceCopy[language].errors.invalid_response}</p>;
  const number = new Intl.NumberFormat(language);
  const date = new Intl.DateTimeFormat(language, {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const fullDate = new Intl.DateTimeFormat(language, {dateStyle: 'medium', timeZone: 'UTC'});
  const count = (value: number) => number.format(value);
  const formatDate = (value: string) => date.format(new Date(value));
  const displayDate = (value: string) => fullDate.format(new Date(value));
  const {summary, points} = data;
  const selected = points[active];
  const step = Math.max(1, Math.ceil(summary.peak_views / 4));
  const selectedLabel = `${displayDate(selected.date)} · ${selected.value === null ? copy.missing : count(selected.value)}`;
  return <ResearchResultLayout lead={{
    id: 'wiki-pageviews-result', badge: copy.source, question: scope.question || fill(copy.question, {title: data.title}),
    answer: fill(copy.answer, {days: count(summary.observed_days), total: count(summary.total)}),
    scope: `${copy.editions[data.edition]} · ${displayDate(data.start)} – ${displayDate(data.end)}`,
  }} caution={<p>{copy.limitations}</p>}
    next={<><p>{copy.followSingle}</p><Link className="entry-link" href="/research?preset=pageviews">{copy.next}</Link></>}
    details={<><p>{copy.method}</p><p><a className="entry-link" href={data.api_url}>{copy.dataLink}</a></p>
      <p><a className="entry-link" href="https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/">{copy.helpLink}</a></p></>}>
    {data.title !== data.requested_title && <p>{fill(copy.resolved, {title: data.requested_title})}</p>}
    <p><a className="entry-link" href={data.article_url}>{copy.articleLink}</a></p>
    <figure className="product-result-card t1-result-chart">
      <figcaption>{copy.chart}</figcaption>
      <TrendPlot points={points} activeIndex={active} ticks={[4, 3, 2, 1, 0].map(value => value * step)}
        chartLabel={copy.chart} formatDate={formatDate} formatValue={count} />
      <label htmlFor="wiki-chart-day">{copy.selectDay}<input id="wiki-chart-day" type="range" min={0} max={points.length - 1}
        value={active} aria-valuetext={selectedLabel} onChange={event => setActive(event.target.valueAsNumber)} /></label>
      <p role="status">{selectedLabel}</p>
      <p>{fill(copy.peak, {value: count(summary.peak_views), date: displayDate(summary.peak_day)})}</p>
      {summary.missing_days > 0 && <p>{fill(copy.gaps, {missing: count(summary.missing_days), days: count(points.length)})}</p>}
    </figure>
    {analysis && <SeriesAnalysisPanel analysis={analysis} labels={[]} runId={runId} saved={saved} />}
  </ResearchResultLayout>;
}

export function WikiComparisonResult({scope, data, analysis, runId, saved}: {
  scope: WikiPageviewScope; data: WikiComparison; analysis: SeriesAnalysis; runId: string; saved?: SeriesDecision;
}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = wikiCopy[language];
  const [active, setActive] = useState(0);
  const [first, second] = data.articles;
  if (!first || !second || !scope.second_title || first.page_id === second.page_id
    || !matchesWikiResult(scope, first) || !matchesWikiResult({...scope, title: scope.second_title}, second)
    || analysis.unit !== 'pageviews' || analysis.series.length !== 2) {
    return <p className="study-error" role="alert">{workspaceCopy[language].errors.invalid_response}</p>;
  }
  const number = new Intl.NumberFormat(language);
  const short = new Intl.DateTimeFormat(language, {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const full = new Intl.DateTimeFormat(language, {dateStyle: 'medium', timeZone: 'UTC'});
  const dateTime = new Intl.DateTimeFormat(language, {dateStyle: 'medium', timeStyle: 'short', timeZone: 'UTC'});
  const day = (value: string) => full.format(new Date(value));
  const counts = [0, 0];
  let shared = 0;
  first.points.forEach((point, index) => {
    const other = second.points[index];
    if (point.value !== null && other.value !== null) {
      counts[0] += point.value; counts[1] += other.value; shared++;
    }
  });
  const titles = {first: first.title, second: second.title};
  const a = first.points[active], b = second.points[active];
  const step = Math.max(1, Math.ceil(Math.max(first.summary.peak_views, second.summary.peak_views) / 4));
  const selected = [day(a.date), ...[a, b].map((point, i) =>
    `${data.articles[i].title} · ${point.value === null ? copy.missing : number.format(point.value)}`)].join(' · ');
  return <ResearchResultLayout lead={{id: 'wiki-comparison-result', badge: copy.source,
    question: scope.question || fill(copy.compareQuestion, titles),
    answer: shared ? fill(copy.comparisonAnswer, {...titles, days: number.format(shared), a: number.format(counts[0]), b: number.format(counts[1])}) : copy.comparisonGap,
    scope: `${copy.editions[scope.edition]} · ${day(scope.start)} – ${day(scope.end)}`}}
    caution={<p>{copy.limitations}</p>} next={<><p>{copy.followComparison}</p>
      <Link className="entry-link" href="/research?preset=wiki-compare">{copy.compare}</Link></>}
    details={<><p>{copy.method}</p><p>{copy.checkedAt} · {dateTime.format(new Date(data.resolved_at))} UTC</p>
      <p>{copy.elapsed} · {dateTime.format(new Date(data.collected_at))} UTC</p>
      {data.articles.map(item => <p key={item.page_id}><a className="entry-link" href={item.article_url}>{item.title}</a> · <a href={item.api_url}>{copy.dataLink}</a></p>)}</>}>
    <figure className="product-result-card t1-result-chart">
      <figcaption>{copy.chart}</figcaption>
      <ul className="trend-legend">{data.articles.map((item, index) => <li key={item.page_id}>
        <i className={index ? 'legend-comparison' : 'legend-observed'} aria-hidden="true" />{item.title}</li>)}</ul>
      <TrendPlot points={first.points} comparison={second.points} ticks={[4, 3, 2, 1, 0].map(v => v * step)} activeIndex={active}
        chartLabel={copy.chart} formatDate={value => short.format(new Date(value))} formatValue={number.format} />
      <label htmlFor="wiki-chart-day">{copy.selectDay}<input id="wiki-chart-day" type="range" min={0} max={first.points.length - 1}
        value={active} aria-valuetext={selected} onChange={event => setActive(event.target.valueAsNumber)} /></label>
      <p role="status">{selected}</p>
    </figure>
    <SeriesAnalysisPanel analysis={analysis} labels={[first.title, second.title]} runId={runId} saved={saved} />
  </ResearchResultLayout>;
}
