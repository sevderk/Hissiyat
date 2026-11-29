'use client';

import {useEffect, useRef, useState} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {firstWikiDay, lastWikiDay, matchesWikiResult, normalizeWikiTitle, validWikiTitle, wikiCopy, wikiSelectedArticles, wikiWindowError,
  type WikiField, type WikiSelection, type WikiPageviewScope, type WikiPageviewResult, type WikiPreview, type WikiComparison} from '@/lib/wiki-pageviews';
import {workspaceCopy, workspaceMessage, workspaceRequest, type Draft, type Run} from '@/lib/research-workspace';
import type {SeriesAnalysis, SeriesDecision} from '@/lib/series-analysis';
import type {JourneyScope} from '@/lib/research-journey-scope';
import {ResearchResultLayout, ResultMetrics} from './research-result-layout';
import {SeriesAnalysisPanel} from './series-analysis';
import {TrendPlot} from './trend-plot';
import {EventAnalystPanel} from './event-analyst';
import {WikiArticleSelection} from './wiki-article-selection';
import {WikiEditBurstStrip} from './wiki-edit-burst';
import {discourseFollowUpHref, liveDiscourseCopy} from '@/lib/live-discourse';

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
  const [preview, setPreview] = useState<WikiPreview | null>(null);
  const [selection, setSelection] = useState<WikiSelection>({});
  const [localEdition, setEdition] = useState<WikiPageviewScope['edition']>(saved?.edition ?? language);
  const [localStart, setStart] = useState(saved?.start ?? '');
  const [localEnd, setEnd] = useState(saved?.end ?? '');
  const [localQuestion, setQuestion] = useState(saved?.question ?? '');
  const [issue, setIssue] = useState<{field: WikiField | 'dates' | 'form'; message: string} | null>(null);
  const [busy, setBusy] = useState(false);
  const running = useRef<AbortController | null>(null);
  const latest = lastWikiDay();
  const title = journey?.article ?? localTitle;
  const edition = journey?.edition ?? localEdition;
  const second = journey?.secondArticle ?? localSecond;
  const start = journey?.start ?? localStart;
  const end = journey?.end ?? localEnd;
  const question = (journey?.question ?? localQuestion).trim();
  const scopeKey = JSON.stringify([active, title, edition, compare, second, start, end, question]);
  const [selectionScope, setSelectionScope] = useState(scopeKey);
  if (selectionScope !== scopeKey) {
    setSelectionScope(scopeKey);
    setPreview(null);
    setSelection({});
    setIssue(null);
  }
  const chosen = wikiSelectedArticles(preview, selection);
  const sameArticle = chosen.length === 2 && chosen[0].page_id === chosen[1].page_id;
  const ready = chosen.length === (compare ? 2 : 1) && !sameArticle;
  useEffect(() => () => running.current?.abort(), [scopeKey]);

  function changeArticle(nextTitle: string, nextEdition: WikiPageviewScope['edition']) {
    if (journey) journey.setArticle(nextTitle, nextEdition);
    else {setTitle(nextTitle); setEdition(nextEdition);}
  }
  function changeDate(bound: 'start' | 'end', value: string) {
    if (journey) journey.setDates(bound === 'start' ? value : start, bound === 'end' ? value : end);
    else if (bound === 'start') setStart(value);
    else setEnd(value);
  }

  async function submit() {
    if (running.current || !active) return;
    const normalized = normalizeWikiTitle(title);
    const secondTitle = normalizeWikiTitle(second);
    if (!validWikiTitle(normalized) || (compare && !validWikiTitle(secondTitle))) {
      setIssue({field: validWikiTitle(normalized) ? 'second_title' : 'title', message: copy.errors.title});
      return;
    }
    if (compare && normalized === secondTitle) {
      setIssue({field: 'second_title', message: workspaceCopy[language].errors.same_wiki_article});
      return;
    }
    const invalid = wikiWindowError(start, end, latest);
    if (invalid) {setIssue({field: 'dates', message: copy.errors[invalid]}); return;}
    if (preview && !ready) return;
    setIssue(null);
    const controller = new AbortController();
    running.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(55000)]);
    setBusy(true);
    try {
      if (!preview) {
        const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'wiki_pageviews'}, signal});
        if (controller.signal.aborted) return;
        const scope: WikiPageviewScope = {source: 'wiki_pageviews', title: normalized, edition, start, end,
          second_title: compare ? secondTitle : null, ...(question && {question})};
        const updated = await workspaceRequest<Draft>('drafts/' + current.id, {method: 'PATCH', data: {version: current.version, scope}, signal});
        if (controller.signal.aborted) return;
        setDraft(updated);
        const data = await workspaceRequest<WikiPreview>('drafts/' + updated.id + '/wiki-preview',
          {method: 'POST', data: {version: updated.version}, signal});
        if (!controller.signal.aborted) setPreview(data);
        return;
      }
      if (!draft) return;
      if (!preview.articles.length) {
        const accepted = await workspaceRequest<WikiPreview>('drafts/' + draft.id + '/wiki-preview',
          {method: 'POST', data: {version: draft.version, selection}, signal});
        if (controller.signal.aborted) return;
        if (accepted.articles.length !== chosen.length || !accepted.articles.every((item, index) => item.page_id === chosen[index].page_id
          && item.title === chosen[index].title && item.article_url === chosen[index].article_url)) {
          setIssue({field: 'form', message: copy.resolution.invalidChoice});
          setPreview(null);
          setSelection({});
          return;
        }
      }
      const run = await workspaceRequest<Run>('runs', {method: 'POST',
        data: {draft_id: draft.id, version: draft.version, permission: true}, signal});
      if (!controller.signal.aborted) {
        router.push('/results/' + run.id);
        journey?.finishQuestion?.();
      }
    } catch (failure) {
      if (controller.signal.aborted) return;
      const code = failure instanceof Error ? failure.message : 'backend_unavailable';
      if (code === 'not_found' || code === 'draft_changed' || code === 'wiki_candidate_invalid' || code === 'wiki_preview_required') {
        setDraft(undefined);
        setPreview(null);
        setSelection({});
      }
      setIssue({field: 'form', message: code === 'wiki_candidate_invalid' ? copy.resolution.invalidChoice : workspaceMessage(workspaceCopy[language], code)});
    } finally {
      running.current = null;
      setBusy(false);
    }
  }

  function fieldIssue(field: WikiField | 'dates' | 'form') {
    return issue?.field === field ? <p id={'wiki-error-' + field} className="study-error" role="alert">{issue.message}</p> : null;
  }
  function slot(field: WikiField) {
    const result = preview?.slots.find(item => item.field === field);
    return ready && result?.status === 'resolved' ? undefined : result;
  }
  function choose(field: WikiField, pageId: number) {
    setSelection({...selection, [field]: pageId});
    setIssue(null);
  }
  return <section id="wiki-pageviews" aria-labelledby="wiki-research-heading">
    <header className="entry-title"><h2 id="wiki-research-heading">{compare ? copy.compare : copy.title}</h2>
      <p>{compare ? copy.compareIntro : copy.intro}</p></header>
    <form className="study-form" noValidate onSubmit={event => {event.preventDefault(); void submit();}}>
      <fieldset disabled={busy}>
        {!journey && <label htmlFor="wiki-question">{copy.questionField}
          <input id="wiki-question" value={localQuestion} maxLength={240} onChange={event => setQuestion(event.target.value)} />
        </label>}
        {comparison === undefined && <label className="study-consent"><input id="wiki-compare" type="checkbox" checked={compare}
          onChange={event => setCompare(event.target.checked)} />{copy.compare}</label>}
        <label htmlFor="wiki-title">{copy.article}</label>
        <input id="wiki-title" value={title} maxLength={200} required aria-invalid={issue?.field === 'title' || slot('title')?.status === 'not_found'}
          aria-describedby={['wiki-title-help', slot('title') && 'wiki-title-resolution', issue?.field === 'title' && 'wiki-error-title'].filter(Boolean).join(' ')}
          onChange={event => changeArticle(event.target.value, edition)} />
        <p id="wiki-title-help">{copy.articleHelp}</p>
        {fieldIssue('title')}
        <WikiArticleSelection slot={slot('title')} fieldId="wiki-title" selected={selection.title} onSelect={id => choose('title', id)} />
        {compare && <><label htmlFor="wiki-second">{copy.second}</label>
          <input id="wiki-second" value={second} maxLength={200} required
            aria-invalid={issue?.field === 'second_title' || slot('second_title')?.status === 'not_found'}
            aria-describedby={[slot('second_title') && 'wiki-second-resolution', issue?.field === 'second_title' && 'wiki-error-second_title'].filter(Boolean).join(' ')}
            onChange={event => {
              if (journey) journey.setSecondArticle(event.target.value);
              else setSecond(event.target.value);
            }} />
          {fieldIssue('second_title')}
          <WikiArticleSelection slot={slot('second_title')} fieldId="wiki-second" selected={selection.second_title}
            onSelect={id => choose('second_title', id)} /></>}
        <label htmlFor="wiki-edition">{copy.edition}</label>
        <select id="wiki-edition" value={edition} onChange={event => changeArticle(title, event.target.value as WikiPageviewScope['edition'])}>
          <option value="tr">{copy.editions.tr}</option><option value="en">{copy.editions.en}</option>
        </select>
        <div className="study-months">
          <label>{copy.start}<input id="wiki-start" type="date" required value={start} min={firstWikiDay} max={latest}
            aria-invalid={issue?.field === 'dates'} aria-describedby={issue?.field === 'dates' ? 'wiki-window wiki-error-dates' : 'wiki-window'}
            onChange={event => changeDate('start', event.target.value)} /></label>
          <label>{copy.end}<input id="wiki-end" type="date" required value={end} min={start || firstWikiDay} max={latest}
            aria-invalid={issue?.field === 'dates'} aria-describedby={issue?.field === 'dates' ? 'wiki-window wiki-error-dates' : 'wiki-window'}
            onChange={event => changeDate('end', event.target.value)} /></label>
        </div>
        <p id="wiki-window">{copy.window}</p>
        {fieldIssue('dates')}
        <p className="entry-boundary">{copy.notice}</p>
        {ready && <div className="entry-note" data-testid="wiki-confirmed-articles">
          <strong>{copy.matched}</strong>
          <ol>{chosen.map(item => <li key={item.page_id}><a className="entry-link"
            href={item.article_url} target="_blank" rel="noreferrer">{item.title}</a>
            {item.requested_title !== item.title && ` (${fill(copy.resolved, {title: item.requested_title})})`}</li>)}</ol>
        </div>}
        {sameArticle && <p className="study-error" role="alert">{workspaceCopy[language].errors.same_wiki_article}</p>}
        <button className="entry-action" type="submit" disabled={Boolean(preview && !ready)}>
          {ready ? compare ? copy.compareRun : copy.run : compare ? copy.resolve : copy.resolveSingle}
        </button>
      </fieldset>
      {busy && <p role="status">{copy.running}</p>}
      {fieldIssue('form')}
    </form>
  </section>;
}

export function WikiPageviewsResult({scope, data, analysis, runId}: {
  scope: WikiPageviewScope; data: WikiPageviewResult; analysis?: SeriesAnalysis; runId: string; saved?: SeriesDecision;
}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = wikiCopy[language];
  const [cursor, setActive] = useState<number>();
  const [trigger, setTrigger] = useState<{date: string; seriesLabel?: string; nonce: number} | null>(null);
  if (!matchesWikiResult(scope, data)) return <p className="study-error" role="alert">{workspaceCopy[language].errors.invalid_response}</p>;
  const number = new Intl.NumberFormat(language);
  const date = new Intl.DateTimeFormat(language, {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const fullDate = new Intl.DateTimeFormat(language, {dateStyle: 'medium', timeZone: 'UTC'});
  const count = (value: number) => number.format(value);
  const formatDate = (value: string) => date.format(new Date(value));
  const displayDate = (value: string) => fullDate.format(new Date(value));
  const {summary, points} = data;
  const active = cursor ?? Math.max(0, points.findIndex(point => point.date === summary.peak_day));
  const selected = points[active];
  const step = Math.max(1, Math.ceil(summary.peak_views / 4));
  const selectedLabel = `${displayDate(selected.date)} · ${selected.value === null ? copy.missing : count(selected.value)}`;
  return <ResearchResultLayout className="measured-result" lead={{
    id: 'wiki-pageviews-result', badge: copy.source, question: scope.question || fill(copy.question, {title: data.title}),
    answer: language === 'tr' ? `“${data.title}” maddesi ${count(summary.total)} kez görüntülendi.`
      : `“${data.title}” received ${count(summary.total)} pageviews.`,
    scope: `${copy.editions[data.edition]} · ${displayDate(data.start)} – ${displayDate(data.end)}`,
  }} measurementNote={<p>{copy.limitations}</p>}
    next={<>
      <p>{copy.followSingle}</p>
      <div className="product-actions">
        <Link className="entry-action" href={discourseFollowUpHref(data.title, data.edition, data.title)}>
          {liveDiscourseCopy[language].followUpButton}
        </Link>
        <Link className="entry-link" href="/research?preset=pageviews">{copy.next}</Link>
      </div>
    </>}
    statistics={analysis && <SeriesAnalysisPanel analysis={analysis} labels={[]} />}
    details={<><p>{copy.method}</p>
      {data.title !== data.requested_title && <p>{fill(copy.resolved, {title: data.requested_title})}</p>}
      <p><a className="entry-link" href={data.article_url}>{copy.articleLink}</a> · <a className="entry-link" href={data.api_url}>{copy.dataLink}</a></p>
      <p><a className="entry-link" href="https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/">{copy.helpLink}</a></p></>}>
    <ResultMetrics items={[
      {label: language === 'tr' ? 'Ölçülen gün' : 'Days with data', value: count(summary.observed_days)},
      {label: language === 'tr' ? 'En çok görüntülenen gün' : 'Highest day', value: count(summary.peak_views), note: displayDate(summary.peak_day)},
      ...(data.edit_activity ? [{
        label: language === 'tr' ? 'Düzenleme Hareketliliği' : 'Edit Activity',
        value: `${count(data.edit_activity.total_edits)}${data.edit_activity.truncated ? '+' : ''}`,
        note: data.edit_activity.peak_day
          ? `${language === 'tr' ? 'Zirve' : 'Peak'}: ${displayDate(data.edit_activity.peak_day)} (${count(data.edit_activity.peak_edits)})`
          : (language === 'tr' ? 'Revizyon yok' : 'No edits'),
      }] : []),
    ]} />
    <figure className="product-result-card t1-result-chart">
      <figcaption>{copy.chart}</figcaption>
      <TrendPlot points={points} activeIndex={active} onSelect={setActive} ticks={[4, 3, 2, 1, 0].map(value => value * step)}
        anomalies={analysis?.anomalies}
        onAnomalyClick={(anomaly, idx) => {
          setActive(idx);
          setTrigger(prev => ({date: anomaly.date, seriesLabel: anomaly.series_label, nonce: (prev?.nonce ?? 0) + 1}));
        }}
        chartLabel={copy.chart} formatDate={formatDate} formatValue={count} />
      <label htmlFor="wiki-chart-day">{copy.selectDay}<input id="wiki-chart-day" type="range" min={0} max={points.length - 1}
        value={active} aria-valuetext={selectedLabel} onChange={event => setActive(event.target.valueAsNumber)} /></label>
      <p className="result-chart-selection" role="status">{selectedLabel}</p>
      {summary.missing_days > 0 && <p className="result-chart-note">{fill(copy.gaps, {missing: count(summary.missing_days), days: count(points.length)})}</p>}
    </figure>
    <WikiEditBurstStrip
      activity={data.edit_activity}
      activeDate={selected.date}
      onSelectDate={iso => {
        const idx = points.findIndex(p => p.date.slice(0, 10) === iso);
        if (idx >= 0) setActive(idx);
      }}
    />
    <EventAnalystPanel
      runId={runId}
      activeDate={selected.date}
      onSelectDate={iso => {
        const idx = points.findIndex(p => p.date.slice(0, 10) === iso);
        if (idx >= 0) setActive(idx);
      }}
      anomalies={analysis?.anomalies}
      triggerDate={trigger}
    />
    <aside className="product-result-card discourse-followup-callout">
      <div>
        <strong>{liveDiscourseCopy[language].followUpButton}</strong>
        <p className="result-chart-note">{liveDiscourseCopy[language].followUpHint}</p>
      </div>
      <Link className="entry-action" href={discourseFollowUpHref(data.title, data.edition, data.title)}>
        {liveDiscourseCopy[language].run}
      </Link>
    </aside>
  </ResearchResultLayout>;
}

export function WikiComparisonResult({scope, data, analysis, runId}: {
  scope: WikiPageviewScope; data: WikiComparison; analysis: SeriesAnalysis; runId: string; saved?: SeriesDecision;
}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = wikiCopy[language];
  const [cursor, setActive] = useState<number>();
  const [trigger, setTrigger] = useState<{date: string; seriesLabel?: string; nonce: number} | null>(null);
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
  const difference = Math.abs(counts[0] - counts[1]);
  const winner = counts[0] > counts[1] ? first.title : second.title;
  const peak = [first, second].reduce((a, b) => a.summary.peak_views >= b.summary.peak_views ? a : b);
  const active = cursor ?? Math.max(0, first.points.findIndex(point => point.date === peak.summary.peak_day));
  const answer = !shared ? copy.comparisonGap : difference
    ? language === 'tr' ? `“${winner}” ortak günlerde ${number.format(difference)} kez daha fazla görüntülendi.`
      : `“${winner}” received ${number.format(difference)} more pageviews on shared days.`
    : language === 'tr' ? 'İki maddenin ortak günlerdeki toplam görüntülemeleri eşit.'
      : 'The two articles had equal total pageviews on shared days.';
  const a = first.points[active], b = second.points[active];
  const step = Math.max(1, Math.ceil(Math.max(first.summary.peak_views, second.summary.peak_views) / 4));
  const selected = [day(a.date), ...[a, b].map((point, i) =>
    `${data.articles[i].title} · ${point.value === null ? copy.missing : number.format(point.value)}`)].join(' · ');
  return <ResearchResultLayout className="measured-result" lead={{id: 'wiki-comparison-result', badge: copy.source,
    question: scope.question || fill(copy.compareQuestion, titles),
    answer,
    scope: `${copy.editions[scope.edition]} · ${day(scope.start)} – ${day(scope.end)}`}}
    measurementNote={<p>{copy.limitations}</p>} next={<><p>{copy.followComparison}</p>
      <div className="product-actions">
        <Link className="entry-action" href={discourseFollowUpHref(first.title, scope.edition, first.title)}>
          {liveDiscourseCopy[language].followUpButton} · {first.title}
        </Link>
        <Link className="entry-link" href="/research?preset=wiki-compare">{copy.compare}</Link>
      </div></>}
    statistics={<SeriesAnalysisPanel analysis={analysis} labels={[first.title, second.title]} />}
    details={<><p>{copy.method}</p><p>{copy.checkedAt} · {dateTime.format(new Date(data.resolved_at))} UTC</p>
      <p>{copy.elapsed} · {dateTime.format(new Date(data.collected_at))} UTC</p>
      {data.articles.map(item => <p key={item.page_id}><a className="entry-link" href={item.article_url}>{item.title}</a> · <a href={item.api_url}>{copy.dataLink}</a></p>)}</>}>
    {shared > 0 && <ResultMetrics items={[
      {label: first.title, value: number.format(counts[0]), note: language === 'tr' ? 'Ortak günlerdeki görüntüleme' : 'Pageviews on shared days'},
      {label: second.title, value: number.format(counts[1]), note: language === 'tr' ? 'Ortak günlerdeki görüntüleme' : 'Pageviews on shared days'},
      {label: language === 'tr' ? 'Karşılaştırılan gün' : 'Days compared', value: number.format(shared)},
    ]} />}
    <figure className="product-result-card t1-result-chart">
      <figcaption>{copy.chart}</figcaption>
      <p className="result-chart-note">{language === 'tr'
        ? `En yüksek günlük sayı ${day(peak.summary.peak_day)} tarihinde “${peak.title}” için ${number.format(peak.summary.peak_views)} idi.`
        : `The highest daily count was ${number.format(peak.summary.peak_views)} for “${peak.title}” on ${day(peak.summary.peak_day)}.`}</p>
      <ul className="trend-legend">{data.articles.map((item, index) => <li key={item.page_id}>
        <i className={index ? 'legend-comparison' : 'legend-observed'} aria-hidden="true" />{item.title}</li>)}</ul>
      <TrendPlot points={first.points} comparison={second.points} ticks={[4, 3, 2, 1, 0].map(v => v * step)} activeIndex={active} onSelect={setActive}
        anomalies={analysis.anomalies}
        onAnomalyClick={(anomaly, idx) => {
          setActive(idx);
          setTrigger(prev => ({date: anomaly.date, seriesLabel: anomaly.series_label, nonce: (prev?.nonce ?? 0) + 1}));
        }}
        chartLabel={copy.chart} formatDate={value => short.format(new Date(value))} formatValue={number.format} />
      <label htmlFor="wiki-chart-day">{copy.selectDay}<input id="wiki-chart-day" type="range" min={0} max={first.points.length - 1}
        value={active} aria-valuetext={selected} onChange={event => setActive(event.target.valueAsNumber)} /></label>
      <p className="result-chart-selection" role="status">{selected}</p>
    </figure>
    <WikiEditBurstStrip
      activity={first.edit_activity}
      articleTitle={first.title}
      activeDate={a.date}
      onSelectDate={iso => {
        const idx = first.points.findIndex(p => p.date.slice(0, 10) === iso);
        if (idx >= 0) setActive(idx);
      }}
    />
    <WikiEditBurstStrip
      activity={second.edit_activity}
      articleTitle={second.title}
      activeDate={a.date}
      onSelectDate={iso => {
        const idx = first.points.findIndex(p => p.date.slice(0, 10) === iso);
        if (idx >= 0) setActive(idx);
      }}
    />
    <EventAnalystPanel
      runId={runId}
      activeDate={a.date}
      onSelectDate={iso => {
        const idx = first.points.findIndex(p => p.date.slice(0, 10) === iso);
        if (idx >= 0) setActive(idx);
      }}
      anomalies={analysis.anomalies}
      divergences={analysis.divergences}
      peakLag={analysis.peak_lag}
      triggerDate={trigger}
    />
    <aside className="product-result-card discourse-followup-callout">
      <div>
        <strong>{liveDiscourseCopy[language].followUpButton}</strong>
        <p className="result-chart-note">{liveDiscourseCopy[language].followUpHint}</p>
      </div>
      <div className="product-actions">
        <Link className="entry-action" href={discourseFollowUpHref(first.title, scope.edition, first.title)}>
          {first.title}
        </Link>
        <Link className="product-secondary" href={discourseFollowUpHref(second.title, scope.edition, second.title)}>
          {second.title}
        </Link>
      </div>
    </aside>
  </ResearchResultLayout>;
}
