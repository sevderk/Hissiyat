'use client';

import {useRef, useState} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {firstWikiDay, lastWikiDay, matchesWikiResult, normalizeWikiTitle, wikiCopy, wikiWindowError,
  type WikiPageviewScope, type WikiPageviewResult} from '@/lib/wiki-pageviews';
import {workspaceCopy, workspaceMessage, workspaceRequest, type Draft, type Run} from '@/lib/research-workspace';
import {ResearchResultLayout} from './research-result-layout';
import {TrendPlot} from './trend-plot';

const fill = (template: string, values: Record<string, string>) =>
  template.replace(/\{([a-z]+)\}/g, (match, key: string) => values[key] ?? match);

export function WikiPageviewsForm({initial}: {initial?: Draft}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = wikiCopy[language];
  const router = useRouter();
  const saved = initial?.scope?.source === 'wiki_pageviews' ? initial.scope : null;
  const [draft, setDraft] = useState(initial);
  const [title, setTitle] = useState(saved?.title ?? '');
  const [edition, setEdition] = useState<WikiPageviewScope['edition']>(saved?.edition ?? language);
  const [start, setStart] = useState(saved?.start ?? '');
  const [end, setEnd] = useState(saved?.end ?? '');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const latest = lastWikiDay();

  async function submit() {
    if (running.current) return;
    const normalized = normalizeWikiTitle(title);
    const invalid = !normalized || normalized === '.' || normalized === '..' || /[#<>\[\]{}|\p{C}]|:\/\//u.test(normalized)
      ? 'title' : wikiWindowError(start, end, latest);
    if (invalid) {setError(copy.errors[invalid]); return;}
    setError('');
    running.current = true;
    setBusy(true);
    try {
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'wiki_pageviews'}});
      setDraft(current);
      const scope: WikiPageviewScope = {source: 'wiki_pageviews', title: normalized, edition, start, end};
      const updated = await workspaceRequest<Draft>('drafts/' + current.id, {method: 'PATCH', data: {version: current.version, scope}});
      setDraft(updated);
      const run = await workspaceRequest<Run>('runs', {method: 'POST',
        data: {draft_id: updated.id, version: updated.version, permission: true}});
      router.push('/results/' + run.id);
    } catch (failure) {
      const code = failure instanceof Error ? failure.message : 'backend_unavailable';
      if (code === 'not_found') setDraft(undefined);
      setError(workspaceMessage(workspaceCopy[language], code));
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  return <section id="wiki-pageviews" aria-labelledby="wiki-research-heading">
    <header className="entry-title"><h1 id="wiki-research-heading">{copy.title}</h1><p>{copy.intro}</p></header>
    <form className="study-form" noValidate onSubmit={event => {event.preventDefault(); void submit();}}>
      <fieldset disabled={busy}>
        <label htmlFor="wiki-title">{copy.article}</label>
        <input id="wiki-title" value={title} maxLength={200} required aria-describedby="wiki-title-help"
          onChange={event => {setTitle(event.target.value); setError('');}} />
        <p id="wiki-title-help">{copy.articleHelp}</p>
        <label htmlFor="wiki-edition">{copy.edition}</label>
        <select id="wiki-edition" value={edition} onChange={event => {setEdition(event.target.value as WikiPageviewScope['edition']); setError('');}}>
          <option value="tr">{copy.editions.tr}</option><option value="en">{copy.editions.en}</option>
        </select>
        <div className="study-months">
          <label>{copy.start}<input id="wiki-start" type="date" required value={start} min={firstWikiDay} max={latest}
            aria-describedby="wiki-window" onChange={event => {setStart(event.target.value); setError('');}} /></label>
          <label>{copy.end}<input id="wiki-end" type="date" required value={end} min={start || firstWikiDay} max={latest}
            aria-describedby="wiki-window" onChange={event => {setEnd(event.target.value); setError('');}} /></label>
        </div>
        <p id="wiki-window">{copy.window}</p>
        <p className="entry-boundary">{copy.notice}</p>
        <button className="entry-action" type="submit">{copy.run}</button>
      </fieldset>
      {busy && <p role="status">{copy.running}</p>}
      {error && <p className="study-error" role="alert">{error}</p>}
    </form>
  </section>;
}

export function WikiPageviewsResult({scope, data}: {scope: WikiPageviewScope; data: WikiPageviewResult}) {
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
    id: 'wiki-pageviews-result', badge: copy.source, question: fill(copy.question, {title: data.title}),
    answer: fill(copy.answer, {days: count(summary.observed_days), total: count(summary.total)}),
    scope: `${copy.editions[data.edition]} · ${displayDate(data.start)} – ${displayDate(data.end)}`,
  }} caution={<p>{copy.limitations}</p>}
    next={<Link className="entry-link" href="/research?preset=pageviews">{copy.next}</Link>}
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
  </ResearchResultLayout>;
}
