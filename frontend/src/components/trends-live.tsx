'use client';

import {useEffect, useMemo, useRef, useState, type FormEvent} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {
  allTrendsGeographies, currentUtcMonth, defaultTrendsMonths, featuredGeographies, formatTrendsGeography,
  liveTrendsCopy, liveTrendsMonthError, validLiveTrendsTerm,
  type LiveTrendsProperty, type LiveTrendsResult, type LiveTrendsScope, type WikiTrendsResult, type WikiTrendsScope,
} from '@/lib/trends-live';
import {
  firstWikiDay, lastWikiDay, matchesWikiResult, normalizeWikiTitle, validWikiTitle, wikiCopy, wikiSelectedArticles,
  wikiWindowError, type WikiPageviewScope, type WikiPreview, type WikiSelection,
} from '@/lib/wiki-pageviews';
import {crossCopy} from '@/lib/cross-study';
import type {JourneyScope} from '@/lib/research-journey-scope';
import type {SeriesAnalysis} from '@/lib/series-analysis';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Draft, type Run} from '@/lib/research-workspace';
import {ResearchResultLayout, ResultMetrics} from './research-result-layout';
import {SeriesAnalysisPanel} from './series-analysis';
import {TrendPlot} from './trend-plot';
import {EventAnalystPanel} from './event-analyst';
import {WikiArticleSelection} from './wiki-article-selection';
import {WikiEditBurstStrip} from './wiki-edit-burst';
import {discourseFollowUpHref, liveDiscourseCopy} from '@/lib/live-discourse';

function fill(template: string, values: Record<string, string>) {
  return template.replace(/\{([a-z]+)\}/g, (match, key: string) => values[key] ?? match);
}

function useTrendsApiConfigured(active: boolean) {
  const [configured, setConfigured] = useState<boolean | null>(null);
  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    workspaceRequest<{trends_api_configured?: boolean}>('capabilities', {method: 'GET', signal: controller.signal})
      .then(data => {
        if (!controller.signal.aborted) setConfigured(data.trends_api_configured === true);
      })
      .catch(() => {
        if (!controller.signal.aborted) setConfigured(null);
      });
    return () => controller.abort();
  }, [active]);
  return configured;
}

function GeographySelect({id, value, onChange, locale}: {
  id: string; value: string; onChange: (value: string) => void; locale: 'tr' | 'en';
}) {
  const options = useMemo(() => {
    const featured = new Set<string>(featuredGeographies);
    const rest = allTrendsGeographies
      .filter(code => !featured.has(code))
      .sort((a, b) => formatTrendsGeography(a, locale).localeCompare(formatTrendsGeography(b, locale), locale));
    return [...featuredGeographies, ...rest];
  }, [locale]);
  return (
    <select id={id} value={value} onChange={event => onChange(event.target.value)}>
      {options.map(code => <option key={code} value={code}>{formatTrendsGeography(code, locale)}</option>)}
    </select>
  );
}

export function LiveTrendsForm({initial, journey, active = true}: {
  initial?: Draft; journey?: JourneyScope; active?: boolean;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = liveTrendsCopy[locale];
  const router = useRouter();
  const saved = initial?.scope?.source === 'trends' ? initial.scope : null;
  const defaults = useMemo(() => defaultTrendsMonths(), []);
  const [draft, setDraft] = useState(initial);
  const [localQuestion, setLocalQuestion] = useState(saved?.question ?? '');
  const [localTerm, setLocalTerm] = useState(saved?.term ?? '');
  const [compare, setCompare] = useState(Boolean(saved?.second_term));
  const [localSecond, setLocalSecond] = useState(saved?.second_term ?? '');
  const [localGeo, setLocalGeo] = useState(saved?.geography ?? 'TR');
  const [start, setStart] = useState(saved?.start ?? defaults.start);
  const [end, setEnd] = useState(saved?.end ?? defaults.end);
  const [property, setProperty] = useState<LiveTrendsProperty>(saved?.property ?? 'web');
  const [category, setCategory] = useState(saved?.category ?? '');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const running = useRef<AbortController | null>(null);
  const configured = useTrendsApiConfigured(active);
  const maxMonth = currentUtcMonth();

  const question = (journey?.question ?? localQuestion).trim();
  const term = journey ? (journey.term ?? '') : localTerm;
  const secondTerm = journey ? (journey.secondTerm ?? '') : localSecond;
  const geography = journey ? (journey.geography ?? 'TR') : localGeo;

  useEffect(() => () => running.current?.abort(), [active]);

  function setTermValue(value: string) {
    setError('');
    if (journey) journey.setTrends({term: value});
    else setLocalTerm(value);
  }
  function setSecondValue(value: string) {
    setError('');
    if (journey) journey.setTrends({secondTerm: value});
    else setLocalSecond(value);
  }
  function setGeoValue(value: string) {
    setError('');
    if (journey) journey.setTrends({geography: value});
    else setLocalGeo(value);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (running.current || !active) return;
    const primary = term.normalize('NFC').trim();
    const secondary = compare ? secondTerm.normalize('NFC').trim() : '';
    if (!validLiveTrendsTerm(primary)) {setError('invalid_term'); return;}
    if (compare) {
      if (!validLiveTrendsTerm(secondary)) {setError('invalid_second_term'); return;}
      if (primary.toLowerCase() === secondary.toLowerCase()) {setError('distinct_terms_required'); return;}
    }
    const monthIssue = liveTrendsMonthError(start, end);
    if (monthIssue) {setError(monthIssue); return;}
    if (category.trim() && !/^0(?:-[0-9]+)*$/.test(category.trim())) {setError('invalid_category'); return;}

    setError('');
    const controller = new AbortController();
    running.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(45000)]);
    setBusy(true);
    try {
      const scope: LiveTrendsScope = {
        source: 'trends',
        term: primary,
        ...(compare && {second_term: secondary}),
        start,
        end,
        geography,
        ...(property !== 'web' && {property}),
        ...(category.trim() && {category: category.trim()}),
        ...(question && {question}),
      };
      const current = draft?.source === 'trends'
        ? draft
        : await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'trends'}, signal});
      if (controller.signal.aborted) return;
      const updated = await workspaceRequest<Draft>('drafts/' + current.id, {
        method: 'PATCH', data: {version: current.version, scope}, signal,
      });
      if (controller.signal.aborted) return;
      setDraft(updated);
      if (updated.access !== 'ready') {
        setError(updated.access);
        return;
      }
      const run = await workspaceRequest<Run>('runs', {
        method: 'POST', data: {draft_id: updated.id, version: updated.version, permission: true}, signal,
      });
      if (!controller.signal.aborted) {
        router.push('/results/' + run.id);
        journey?.finishQuestion?.();
      }
    } catch (failure) {
      if (controller.signal.aborted) return;
      const code = failure instanceof WorkspaceError ? failure.message : 'backend_unavailable';
      if (code === 'not_found' || code === 'draft_changed') setDraft(undefined);
      setError(code);
    } finally {
      running.current = null;
      setBusy(false);
    }
  }

  return (
    <section id="trends-live-form" aria-labelledby="trends-live-heading">
      <header className="entry-title">
        {journey ? <h2 id="trends-live-heading">{copy.title}</h2> : <h1 id="trends-live-heading">{copy.title}</h1>}
        <p>{copy.intro}</p>
      </header>
      {configured === false && (
        <aside className="entry-note" role="status" data-testid="trends-key-missing-notice">
          <strong>{copy.keyMissingTitle}</strong>
          <p>{copy.keyMissingBody}</p>
        </aside>
      )}
      {configured === true && <p className="entry-boundary" data-testid="trends-key-ready-notice">{copy.keyReady}</p>}
      <form className="study-form" noValidate onSubmit={submit}>
        <fieldset disabled={busy}>
          {!journey && (
            <label htmlFor="trends-live-question">{copy.question}
              <input id="trends-live-question" value={localQuestion} maxLength={240}
                onChange={event => setLocalQuestion(event.target.value)} />
            </label>
          )}
          <label htmlFor="trends-live-term">{copy.term}</label>
          <input id="trends-live-term" value={term} maxLength={120} required placeholder={copy.termPlaceholder}
            onChange={event => setTermValue(event.target.value)} />
          <label className="study-consent">
            <input id="trends-live-compare" type="checkbox" checked={compare}
              onChange={event => {setCompare(event.target.checked); setError('');}} />
            {copy.compareToggle}
          </label>
          {compare && (
            <>
              <label htmlFor="trends-live-second">{copy.secondTerm}</label>
              <input id="trends-live-second" value={secondTerm} maxLength={120} required placeholder={copy.secondPlaceholder}
                onChange={event => setSecondValue(event.target.value)} />
            </>
          )}
          <label htmlFor="trends-live-geo">{copy.geography}</label>
          <GeographySelect id="trends-live-geo" value={geography} onChange={setGeoValue} locale={locale} />
          <div className="study-months">
            <label>{copy.startMonth}
              <input id="trends-live-start" type="month" required value={start} min="2000-01" max={maxMonth}
                onChange={event => {setStart(event.target.value); setError('');}} />
            </label>
            <label>{copy.endMonth}
              <input id="trends-live-end" type="month" required value={end} min={start || '2000-01'} max={maxMonth}
                onChange={event => {setEnd(event.target.value); setError('');}} />
            </label>
          </div>
          <p>{copy.monthHelp}</p>
          <details className="product-disclosure">
            <summary>{copy.optionalFilters}</summary>
            <label htmlFor="trends-live-property">{copy.property}
              <select id="trends-live-property" value={property}
                onChange={event => setProperty(event.target.value as LiveTrendsProperty)}>
                {(Object.entries(copy.channels) as [LiveTrendsProperty, string][]).map(([key, label]) => (
                  <option key={key} value={key}>{label}</option>
                ))}
              </select>
            </label>
            <label htmlFor="trends-live-category">{copy.category}
              <input id="trends-live-category" value={category} maxLength={30} placeholder="0-3"
                onChange={event => {setCategory(event.target.value); setError('');}} />
            </label>
          </details>
          <button id="trends-live-submit" className="entry-action" type="submit">{copy.run}</button>
        </fieldset>
        {busy && <p role="status">{copy.running}</p>}
        {error && (
          <p className="study-error" role="alert">
            {Object.hasOwn(copy.errors, error)
              ? copy.errors[error as keyof typeof copy.errors]
              : workspaceMessage(workspaceCopy[locale], error)}
          </p>
        )}
      </form>
    </section>
  );
}

export function LiveTrendsResultView({runId, scope, data, analysis}: {
  runId: string; scope: LiveTrendsScope; data: LiveTrendsResult; analysis?: SeriesAnalysis;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = liveTrendsCopy[locale];
  const [cursor, setActive] = useState<number>();
  const [trigger, setTrigger] = useState<{date: string; seriesLabel?: string; nonce: number} | null>(null);
  const primary = data.series[0];
  const secondary = data.series[1];
  if (!primary || !primary.points.length) {
    return <p className="study-error" role="alert">{workspaceCopy[locale].errors.invalid_response}</p>;
  }
  const number = new Intl.NumberFormat(locale, {maximumFractionDigits: 2});
  const shortDate = new Intl.DateTimeFormat(locale, {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const fullDate = new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeZone: 'UTC'});
  const fmtShort = (value: string) => shortDate.format(new Date(value.includes('T') ? value : value + 'T00:00:00Z'));
  const fmtFull = (value: string) => fullDate.format(new Date(value.includes('T') ? value : value + 'T00:00:00Z'));
  const geoLabel = formatTrendsGeography(data.requested_geography, locale);
  const fictional = data.source === 'fictional_trends_research';
  const allValues = data.series.flatMap(s => s.points.map(p => p.value ?? 0));
  const maxVal = Math.max(1, ...allValues);
  const step = Math.max(1, Math.ceil(maxVal / 4));
  const ticks = [4, 3, 2, 1, 0].map(v => v * step);
  const peakDate = primary.summary.peak_period;
  const defaultIdx = peakDate ? Math.max(0, primary.points.findIndex(p => p.date === peakDate)) : 0;
  const active = cursor ?? defaultIdx;
  const pointA = primary.points[active] ?? primary.points[0];
  const pointB = secondary?.points[active];
  const displayVal = (p: {value: number | null; status: string}) =>
    p.value === null ? copy.missing : p.value === 0 ? copy.ambiguousZero : `${number.format(p.value)} ${copy.indexUnit}`;
  const selectedLabel = secondary && pointB
    ? `${fmtFull(pointA.date)} · ${primary.term}: ${displayVal(pointA)} · ${secondary.term}: ${displayVal(pointB)}`
    : `${fmtFull(pointA.date)} · ${displayVal(pointA)}`;

  const directionMap = {
    increased: workspaceCopy[locale].up,
    decreased: workspaceCopy[locale].down,
    unchanged: workspaceCopy[locale].same,
    insufficient: workspaceCopy[locale].insufficient,
  };
  const question = scope.question || (secondary
    ? fill(copy.compareQuestion, {first: primary.term, second: secondary.term})
    : fill(copy.defaultQuestion, {term: primary.term}));

  const answer = secondary
    ? (locale === 'tr'
      ? `“${primary.term}” en yüksek ${primary.summary.peak_value != null ? number.format(primary.summary.peak_value) : '—'}, “${secondary.term}” en yüksek ${secondary.summary.peak_value != null ? number.format(secondary.summary.peak_value) : '—'} değerine ulaştı.`
      : `“${primary.term}” peaked at ${primary.summary.peak_value != null ? number.format(primary.summary.peak_value) : '—'} and “${secondary.term}” peaked at ${secondary.summary.peak_value != null ? number.format(secondary.summary.peak_value) : '—'}.`)
    : directionMap[primary.summary.direction];

  return (
    <ResearchResultLayout
      className="measured-result"
      lead={{
        id: 'live-trends-result',
        badge: fictional ? copy.fictionalBadge : copy.sourceBadge,
        question,
        answer,
        scope: `${geoLabel} · ${data.start_month} – ${data.end_month} · ${copy.cadences[data.cadence]}`,
      }}
      measurementNote={<p>{copy.measurementNote}</p>}
      next={<>
        <p>{copy.follow}</p>
        <div className="product-actions">
          <Link className="entry-action" href={discourseFollowUpHref(primary.term, locale)}>
            {liveDiscourseCopy[locale].followUpButton}
          </Link>
          <Link className="entry-link" href="/research?preset=trends-live">{copy.nextLink}</Link>
        </div>
      </>}
      statistics={analysis && <SeriesAnalysisPanel analysis={analysis} labels={data.series.map(s => s.term)} />}
      details={
        <>
          <p>{data.cached ? copy.cachedNote : copy.liveNote}</p>
          <p>{fill(copy.requestedGeoNote, {geo: geoLabel})}</p>
          <p>{copy.cadenceLabel} · {copy.cadences[data.cadence]}</p>
          <p>{copy.ambiguousZeros} · {number.format(primary.summary.ambiguous_zero)}</p>
          {!fictional && (
            <p><a className="entry-link" href="https://developers.google.com/search/apis/trends" target="_blank" rel="noreferrer">
              Google Trends Research API
            </a></p>
          )}
        </>
      }
    >
      <ResultMetrics items={[
        ...(primary.summary.peak_period && primary.summary.peak_value != null ? [{
          label: secondary ? `${primary.term} · ${copy.highestPeriod}` : copy.highestPeriod,
          value: number.format(primary.summary.peak_value),
          note: fmtFull(primary.summary.peak_period),
        }] : []),
        ...(secondary?.summary.peak_period && secondary.summary.peak_value != null ? [{
          label: `${secondary.term} · ${copy.highestPeriod}`,
          value: number.format(secondary.summary.peak_value),
          note: fmtFull(secondary.summary.peak_period),
        }] : []),
        {label: copy.usablePeriods, value: `${number.format(primary.summary.nonzero)} / ${number.format(primary.points.length)}`},
        {label: copy.cadenceLabel, value: copy.cadences[data.cadence]},
      ]} />
      <figure className="product-result-card t1-result-chart" data-testid="live-trends-chart">
        <figcaption>{copy.chartTitle}</figcaption>
        {secondary && (
          <ul className="trend-legend">
            {data.series.map((item, idx) => (
              <li key={item.term}><i className={idx ? 'legend-comparison' : 'legend-observed'} aria-hidden="true" />{item.term}</li>
            ))}
          </ul>
        )}
        <TrendPlot
          points={primary.points}
          comparison={secondary?.points}
          ticks={ticks}
          activeIndex={active}
          onSelect={setActive}
          anomalies={analysis?.anomalies}
          onAnomalyClick={(anomaly, idx) => {
            setActive(idx);
            setTrigger(prev => ({date: anomaly.date, seriesLabel: anomaly.series_label, nonce: (prev?.nonce ?? 0) + 1}));
          }}
          chartLabel={copy.chartTitle}
          formatDate={fmtShort}
          formatValue={number.format}
        />
        {primary.points.length > 1 && (
          <label htmlFor="live-trends-day">
            {copy.selectPeriod}
            <input id="live-trends-day" type="range" min={0} max={primary.points.length - 1}
              value={active} aria-valuetext={selectedLabel}
              onChange={event => setActive(event.target.valueAsNumber)} />
          </label>
        )}
        <p className="result-chart-selection" role="status">{selectedLabel}</p>
      </figure>
      <EventAnalystPanel
        runId={runId}
        activeDate={pointA.date}
        onSelectDate={iso => {
          const idx = primary.points.findIndex(p => p.date.slice(0, 10) === iso);
          if (idx >= 0) setActive(idx);
        }}
        anomalies={analysis?.anomalies}
        divergences={analysis?.divergences}
        peakLag={analysis?.peak_lag}
        triggerDate={trigger}
      />
      <aside className="product-result-card discourse-followup-callout">
        <div>
          <strong>{liveDiscourseCopy[locale].followUpButton}</strong>
          <p className="result-chart-note">{liveDiscourseCopy[locale].followUpHint}</p>
        </div>
        <div className="product-actions">
          <Link className="entry-action" href={discourseFollowUpHref(primary.term, locale)}>
            {secondary ? primary.term : liveDiscourseCopy[locale].run}
          </Link>
          {secondary && (
            <Link className="product-secondary" href={discourseFollowUpHref(secondary.term, locale)}>
              {secondary.term}
            </Link>
          )}
        </div>
      </aside>
    </ResearchResultLayout>
  );
}

export function WikiTrendsForm({initial, journey, active = true}: {
  initial?: Draft; journey?: JourneyScope; active?: boolean;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = liveTrendsCopy[locale];
  const wx = copy.wikiCross;
  const wiki = wikiCopy[locale];
  const router = useRouter();
  const prior = initial?.scope?.source === 'wiki_trends' ? initial.scope : undefined;
  const [draft, setDraft] = useState(initial);
  const [localQuestion, setLocalQuestion] = useState(prior?.question ?? '');
  const [localTitle, setLocalTitle] = useState(prior?.wiki.title ?? '');
  const [localEdition, setLocalEdition] = useState<WikiPageviewScope['edition']>(prior?.wiki.edition ?? locale);
  const [localStart, setLocalStart] = useState(prior?.wiki.start ?? '');
  const [localEnd, setLocalEnd] = useState(prior?.wiki.end ?? '');
  const [localTerm, setLocalTerm] = useState(prior?.term ?? '');
  const [localGeo, setLocalGeo] = useState(prior?.geography ?? 'TR');
  const [preview, setPreview] = useState<WikiPreview | null>(null);
  const [selection, setSelection] = useState<WikiSelection>({});
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const running = useRef<AbortController | null>(null);
  const configured = useTrendsApiConfigured(active);
  const latest = lastWikiDay();

  const question = (journey?.question ?? localQuestion).trim();
  const article = journey?.article ?? localTitle;
  const edition = journey?.edition ?? localEdition;
  const start = journey?.start ?? localStart;
  const end = journey?.end ?? localEnd;
  const term = journey ? (journey.term ?? '') : localTerm;
  const geography = journey ? (journey.geography ?? 'TR') : localGeo;

  const scopeKey = JSON.stringify([active, question, article, edition, start, end, term, geography]);
  const [currentKey, setCurrentKey] = useState(scopeKey);
  if (currentKey !== scopeKey) {
    setCurrentKey(scopeKey);
    setPreview(null);
    setSelection({});
    setConfirmed(false);
    setError('');
  }
  useEffect(() => () => running.current?.abort(), [scopeKey]);

  const choice = wikiSelectedArticles(preview, selection)[0];
  const slot = preview?.slots[0];

  function changeArticle(nextTitle: string, nextEdition: WikiPageviewScope['edition']) {
    if (journey) journey.setArticle(nextTitle, nextEdition);
    else {setLocalTitle(nextTitle); setLocalEdition(nextEdition);}
  }
  function changeDates(nextStart: string, nextEnd: string) {
    if (journey) journey.setDates(nextStart, nextEnd);
    else {setLocalStart(nextStart); setLocalEnd(nextEnd);}
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (running.current || !active || (preview && (!choice || !confirmed))) return;
    const normalizedTitle = normalizeWikiTitle(article);
    if (!validWikiTitle(normalizedTitle)) {setError('wiki_title_required'); return;}
    const normalizedTerm = term.normalize('NFC').trim();
    if (!validLiveTrendsTerm(normalizedTerm)) {setError('invalid_term'); return;}
    const invalidWindow = wikiWindowError(start, end, latest);
    if (invalidWindow) {setError('wiki_date_' + invalidWindow); return;}

    setError('');
    const controller = new AbortController();
    running.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(55000)]);
    setBusy(true);
    try {
      const scope: WikiTrendsScope = {
        source: 'wiki_trends',
        ...(question && {question}),
        wiki: {source: 'wiki_pageviews', title: normalizedTitle, edition, start, end},
        term: normalizedTerm,
        geography,
      };
      const current = draft?.source === 'wiki_trends'
        ? draft
        : await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'wiki_trends'}, signal});
      if (controller.signal.aborted) return;
      if (!preview) {
        const updated = await workspaceRequest<Draft>('drafts/' + current.id, {
          method: 'PATCH', data: {version: current.version, scope}, signal,
        });
        if (controller.signal.aborted) return;
        setDraft(updated);
        if (updated.access !== 'ready') {
          setError(updated.access);
          return;
        }
        const identity = await workspaceRequest<WikiPreview>('drafts/' + updated.id + '/wiki-preview', {
          method: 'POST', data: {version: updated.version}, signal,
        });
        if (!controller.signal.aborted) {
          setConfirmed(false);
          setPreview(identity);
        }
        return;
      }
      if (!preview.articles.length) {
        const accepted = await workspaceRequest<WikiPreview>('drafts/' + current.id + '/wiki-preview', {
          method: 'POST', data: {version: current.version, selection}, signal,
        });
        if (controller.signal.aborted) return;
        if (accepted.articles.length !== 1 || accepted.articles[0].page_id !== choice.page_id) {
          throw new WorkspaceError('wiki_candidate_invalid');
        }
      }
      const run = await workspaceRequest<Run>('runs', {
        method: 'POST',
        data: {draft_id: current.id, version: current.version, permission: true, mapping_confirmed: true},
        signal,
      });
      if (!controller.signal.aborted) {
        router.push('/results/' + run.id);
        journey?.finishQuestion?.();
      }
    } catch (failure) {
      if (controller.signal.aborted) return;
      const code = failure instanceof WorkspaceError ? failure.message : 'backend_unavailable';
      if (['not_found', 'draft_changed', 'cross_mapping_required', 'wiki_preview_required', 'wiki_candidate_invalid'].includes(code)) {
        setDraft(undefined);
        setPreview(null);
        setSelection({});
        setConfirmed(false);
      }
      setError(code);
    } finally {
      running.current = null;
      setBusy(false);
    }
  }

  return (
    <section id="wiki-trends-form" aria-labelledby="wiki-trends-heading">
      <header className="entry-title">
        {journey ? <h2 id="wiki-trends-heading">{wx.title}</h2> : <h1 id="wiki-trends-heading">{wx.title}</h1>}
        <p>{wx.intro}</p>
      </header>
      {configured === false && (
        <aside className="entry-note" role="status" data-testid="wiki-trends-key-missing">
          <strong>{copy.keyMissingTitle}</strong>
          <p>{copy.keyMissingBody}</p>
        </aside>
      )}
      <form className="study-form" noValidate onSubmit={submit}>
        <fieldset disabled={busy}>
          {!journey && (
            <label htmlFor="wt-question">{copy.question}
              <input id="wt-question" maxLength={240} value={localQuestion}
                onChange={event => setLocalQuestion(event.target.value)} />
            </label>
          )}
          <label htmlFor="wt-title">{wiki.article}</label>
          <input id="wt-title" required maxLength={200} value={article}
            onChange={event => changeArticle(event.target.value, edition)} />
          <WikiArticleSelection slot={slot?.status === 'resolved' ? undefined : slot} fieldId="wt-title"
            selected={selection.title} onSelect={id => {setSelection({title: id}); setConfirmed(false); setError('');}} />
          <label htmlFor="wt-edition">{wiki.edition}</label>
          <select id="wt-edition" value={edition}
            onChange={event => changeArticle(article, event.target.value as WikiPageviewScope['edition'])}>
            <option value="tr">{wiki.editions.tr}</option>
            <option value="en">{wiki.editions.en}</option>
          </select>
          <label htmlFor="wt-term">{wx.termLabel}</label>
          <input id="wt-term" required maxLength={120} value={term} placeholder={copy.termPlaceholder}
            onChange={event => journey ? journey.setTrends({term: event.target.value}) : setLocalTerm(event.target.value)} />
          <label htmlFor="wt-geo">{copy.geography}</label>
          <GeographySelect id="wt-geo" value={geography}
            onChange={value => journey ? journey.setTrends({geography: value}) : setLocalGeo(value)} locale={locale} />
          <div className="study-months">
            <label>{wiki.start}
              <input id="wt-start" type="date" required value={start} min={firstWikiDay} max={latest}
                onChange={event => changeDates(event.target.value, end)} />
            </label>
            <label>{wiki.end}
              <input id="wt-end" type="date" required value={end} min={start || firstWikiDay} max={latest}
                onChange={event => changeDates(start, event.target.value)} />
            </label>
          </div>
          <p>{wiki.window}</p>
          {preview && choice && (
            <div className="entry-note" data-testid="wiki-trends-confirmed-mapping">
              <p>Wikipedia · <a href={choice.article_url} target="_blank" rel="noreferrer">{choice.title}</a> · {wiki.editions[edition]}</p>
              <p>Google Trends API · {term.trim()} · {formatTrendsGeography(geography, locale)}</p>
              <label className="study-consent">
                <input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />
                {wx.confirm}
              </label>
            </div>
          )}
          <button id="wt-submit" className="entry-action" type="submit" disabled={Boolean(preview) && (!choice || !confirmed)}>
            {choice ? wx.run : wx.preview}
          </button>
        </fieldset>
        {busy && <p role="status">{copy.running}</p>}
        {error && (
          <p role="alert" className="study-error">
            {error.startsWith('wiki_date_')
              ? wiki.errors[error.slice(10) as keyof typeof wiki.errors]
              : Object.hasOwn(copy.errors, error)
                ? copy.errors[error as keyof typeof copy.errors]
                : workspaceMessage(workspaceCopy[locale], error)}
          </p>
        )}
      </form>
    </section>
  );
}

export function WikiTrendsResultView({runId, scope, data}: {runId: string; scope: WikiTrendsScope; data: WikiTrendsResult}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = liveTrendsCopy[locale];
  const wx = copy.wikiCross;
  const cross = crossCopy[locale];
  const wiki = wikiCopy[locale];
  const [active, setActive] = useState(0);
  const [trigger, setTrigger] = useState<{date: string; seriesLabel?: string; nonce: number} | null>(null);
  if (!matchesWikiResult(scope.wiki, data.wiki) || !data.wiki.points.length || !data.trends.points.length) {
    return <p role="alert" className="study-error">{workspaceCopy[locale].errors.invalid_response}</p>;
  }
  const number = new Intl.NumberFormat(locale, {maximumFractionDigits: 2});
  const dateFmt = new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeZone: 'UTC'});
  const fmt = (value: string) => dateFmt.format(new Date(value.includes('T') ? value : value + 'T00:00:00Z'));
  const wikiStep = Math.max(1, Math.ceil(data.wiki.summary.peak_views / 4));
  const trendsMax = Math.max(1, ...data.trends.points.map(p => p.value ?? 0));
  const trendsStep = Math.max(1, Math.ceil(trendsMax / 4));
  const alignedDaily = data.trends.cadence === 'daily' && data.trends.points.length === data.wiki.points.length;
  const selectedWiki = data.wiki.points[Math.min(active, data.wiki.points.length - 1)];
  const selectedTrends = alignedDaily
    ? data.trends.points[Math.min(active, data.trends.points.length - 1)]
    : data.trends.points[Math.min(Math.floor((active / Math.max(1, data.wiki.points.length - 1)) * (data.trends.points.length - 1)), data.trends.points.length - 1)];
  const geoLabel = formatTrendsGeography(data.trends.requested_geography, locale);

  const bothDirections = data.directions[0] === 'rising'
    ? (locale === 'tr' ? 'Her iki ölçümün son hafta ortalaması ilk haftadan yüksekti.' : 'Both measures averaged higher in the last week than in the first.')
    : data.directions[0] === 'falling'
      ? (locale === 'tr' ? 'Her iki ölçümün son hafta ortalaması ilk haftadan düşüktü.' : 'Both measures averaged lower in the last week than in the first.')
      : cross.flatBoth;
  const answer = data.direction === 'same' ? bothDirections
    : data.direction === 'different'
      ? (locale === 'tr' ? 'İlk haftadan son haftaya canlı arama ilgisi ve sayfa görüntülemeleri farklı yönlerde değişti.'
        : 'Live search interest and pageviews moved in different directions between the first and last weeks.')
      : cross.unknown;

  const charts = [
    {
      title: wx.wikiChart,
      subtitle: `${data.wiki.title} · ${wiki.editions[data.wiki.edition]}`,
      points: data.wiki.points,
      selected: selectedWiki,
      unit: cross.viewUnit,
      ticks: [4, 3, 2, 1, 0].map(v => v * wikiStep),
      isTrends: false,
      anomalies: (data.anomalies ?? []).filter(a => a.series_label.startsWith('Wikipedia:')),
    },
    {
      title: wx.trendsChart,
      subtitle: `${data.trends.term} · ${geoLabel} · ${copy.cadences[data.trends.cadence]}`,
      points: data.trends.points,
      selected: selectedTrends,
      unit: copy.indexUnit,
      ticks: [4, 3, 2, 1, 0].map(v => v * trendsStep),
      isTrends: true,
      anomalies: (data.anomalies ?? []).filter(a => a.series_label.startsWith('Google Trends:')),
    },
  ];

  return (
    <ResearchResultLayout
      className="measured-result"
      lead={{
        id: 'wiki-trends-result',
        questionAsHeading: true,
        badge: wx.badge,
        question: scope.question || fill(wx.defaultQuestion, {article: data.wiki.title, term: data.trends.term}),
        answer,
        scope: `${fmt(scope.wiki.start)} – ${fmt(scope.wiki.end)} · ${geoLabel}`,
      }}
      measurementNote={<p>{wx.limit}</p>}
      next={<>
        <p>{wx.follow}</p>
        <div className="product-actions">
          <Link className="entry-action" href={discourseFollowUpHref(data.trends.term, data.wiki.edition, data.wiki.title)}>
            {liveDiscourseCopy[locale].followUpButton}
          </Link>
          <Link className="entry-link" href="/research?preset=wiki-trends">{wx.title}</Link>
        </div>
      </>}
      statistics={
        <>
          {charts.map((chart, index) => {
            const summary = data.summaries[index];
            const windows = summary.windows;
            return (
              <section key={chart.title}>
                <h3>{chart.title}</h3>
                <p>{cross.available} · {number.format(summary.used)} / {number.format(summary.slots)}</p>
                {windows ? (
                  <p>{cross.windows} · {number.format(windows.first.mean)} → {number.format(windows.last.mean)} {chart.unit}.
                    {' '}{cross.delta} {number.format(windows.difference)} {chart.unit}
                    {windows.relative_percent !== null && ` (${number.format(windows.relative_percent)}%)`}.</p>
                ) : <p>{cross.noWindow}</p>}
                <p>{cross.spikes} · {number.format(summary.unusual_count)}</p>
              </section>
            );
          })}
          <p>{cross.coverage} · {number.format(data.paired_days)} / {number.format(data.wiki.points.length)}</p>
        </>
      }
      details={
        <>
          <p>{wx.method}</p>
          <p>{data.trends.cached ? copy.cachedNote : copy.liveNote}</p>
          <p>{fill(copy.requestedGeoNote, {geo: geoLabel})}</p>
          <p>{copy.ambiguousZeros} · {number.format(data.trends_ambiguous_zero)}</p>
          <p><a className="entry-link" href={data.wiki.article_url} target="_blank" rel="noreferrer">{data.wiki.title}</a> · {wiki.editions[data.wiki.edition]}</p>
          <p>Wikimedia Analytics · UTC · <time dateTime={data.collected_at}>{fmt(data.collected_at)}</time></p>
        </>
      }
    >
      <ResultMetrics items={charts.flatMap((chart, index) => {
        const peak = data.summaries[index].peak;
        return peak ? [{label: `${chart.title} · ${cross.peak}`, value: `${number.format(peak.value)} ${chart.unit}`, note: fmt(peak.date)}] : [];
      })} />
      {!alignedDaily && (
        <p className="entry-note">{fill(wx.cadenceMismatch, {cadence: copy.cadences[data.trends.cadence]})}</p>
      )}
      <label htmlFor="wiki-trends-day">
        {wiki.selectDay} · {fmt(selectedWiki.date)}
        <input id="wiki-trends-day" type="range" min={0} max={data.wiki.points.length - 1}
          value={active} onChange={event => setActive(event.target.valueAsNumber)} aria-valuetext={fmt(selectedWiki.date)} />
      </label>
      {charts.map(chart => (
        <figure className="product-result-card t1-result-chart" key={chart.title}>
          <figcaption>{chart.title}</figcaption>
          <p className="result-chart-note">{chart.subtitle}</p>
          <TrendPlot
            points={chart.points}
            activeIndex={alignedDaily ? active : undefined}
            onSelect={alignedDaily ? setActive : undefined}
            anomalies={chart.anomalies}
            onAnomalyClick={anomaly => {
              const idx = data.wiki.points.findIndex(p => p.date.slice(0, 10) === anomaly.date.slice(0, 10));
              if (idx >= 0) setActive(idx);
              setTrigger(prev => ({date: anomaly.date, seriesLabel: anomaly.series_label, nonce: (prev?.nonce ?? 0) + 1}));
            }}
            ticks={chart.ticks}
            chartLabel={chart.title}
            formatDate={fmt}
            formatValue={number.format}
          />
          <p className="result-chart-selection" role="status">
            {fmt(chart.selected.date)} · {chart.selected.value === null
              ? copy.missing
              : chart.isTrends && chart.selected.value === 0
                ? copy.ambiguousZero
                : `${number.format(chart.selected.value)} ${chart.unit}`}
          </p>
        </figure>
      ))}
      <WikiEditBurstStrip
        activity={data.wiki.edit_activity}
        articleTitle={data.wiki.title}
        activeDate={selectedWiki.date}
        onSelectDate={iso => {
          const idx = data.wiki.points.findIndex(p => p.date.slice(0, 10) === iso);
          if (idx >= 0) setActive(idx);
        }}
      />
      <EventAnalystPanel
        runId={runId}
        activeDate={selectedWiki.date}
        onSelectDate={iso => {
          const idx = data.wiki.points.findIndex(p => p.date.slice(0, 10) === iso);
          if (idx >= 0) setActive(idx);
        }}
        anomalies={data.anomalies}
        divergences={data.divergences}
        peakLag={data.peak_lag}
        triggerDate={trigger}
      />
      <aside className="product-result-card discourse-followup-callout">
        <div>
          <strong>{liveDiscourseCopy[locale].followUpButton}</strong>
          <p className="result-chart-note">{liveDiscourseCopy[locale].followUpHint}</p>
        </div>
        <Link className="entry-action" href={discourseFollowUpHref(data.trends.term, data.wiki.edition, data.wiki.title)}>
          {liveDiscourseCopy[locale].run}
        </Link>
      </aside>
    </ResearchResultLayout>
  );
}
