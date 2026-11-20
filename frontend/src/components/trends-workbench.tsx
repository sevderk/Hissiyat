'use client';

import {useRef, useState} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {graphMode, modes, readTrendsQuestion, type StudyGeography, type StudyProperty,
  type TrendsMode, type TrendsStudyScope} from '@/lib/trends-study';
import {trendsStudyCopy} from '@/lib/trends-study-copy';
import {workspaceCopy, workspaceMessage, workspaceRequest, type Draft, type Run, type TrendsDraft} from '@/lib/research-workspace';

type Review = {access: string; fictional: boolean; credential_configured: boolean; scope_approved: boolean; summary_reviewed: boolean};

export function TrendsWorkbench({local, initial, expanded = false, initialMode = 'series'}: {
  local: boolean; initial?: Draft; expanded?: boolean; initialMode?: TrendsMode;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = trendsStudyCopy[locale];
  const router = useRouter();
  const saved = initial?.scope?.source === 'trends_simulation' ? initial.scope : null;
  const [question, setQuestion] = useState('');
  const [opened, setOpened] = useState(expanded || Boolean(saved));
  const [intent, setIntent] = useState<TrendsMode[]>([]);
  const [unsupported, setUnsupported] = useState(false);
  const [mode, setMode] = useState<TrendsMode>(saved?.mode ?? initialMode);
  const [term, setTerm] = useState(saved?.terms[0] ?? '');
  const [second, setSecond] = useState(saved?.terms[1] ?? '');
  const [geo, setGeo] = useState<StudyGeography | ''>(saved?.geography ?? '');
  const [start, setStart] = useState(saved?.start_month ?? '');
  const [end, setEnd] = useState(saved?.end_month ?? '');
  const [day, setDay] = useState(saved?.day ?? '');
  const [property, setProperty] = useState<StudyProperty>(saved?.property ?? 'web');
  const [category, setCategory] = useState(saved?.category ?? '');
  const [draft, setDraft] = useState(initial);
  const [review, setReview] = useState<Review | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const executing = useRef(false);
  const scopeHeading = useRef<HTMLHeadingElement>(null);
  const graph = graphMode(mode);
  const ranking = mode === 'historical_trending_searches';
  const canCheck = mode === 'series' && geo === 'TR' && property === 'web' && !category && !term.trim().startsWith('/');
  const latestMonth = new Date(Date.UTC(new Date().getUTCFullYear(), new Date().getUTCMonth(), 0)).toISOString().slice(0, 7);
  const region = new Intl.DisplayNames(locale, {type: 'region'});

  function changed() {
    setReview(null);
    setError('');
  }

  function choose(value: string, preferred?: TrendsMode) {
    if (!value.trim()) return;
    const parsed = readTrendsQuestion(value);
    setQuestion(value);
    setIntent(parsed.intents);
    setUnsupported(parsed.unsupported);
    setMode(preferred ?? parsed.intents[0] ?? 'series');
    setTerm(parsed.terms[0] ?? '');
    setSecond(parsed.terms[1] ?? '');
    setStart(parsed.start); setEnd(parsed.end); setGeo(parsed.geography ?? ''); setDay(parsed.day);
    setProperty('web'); setCategory('');
    changed();
    setOpened(true);
    requestAnimationFrame(() => scopeHeading.current?.focus());
  }

  function buildScope(simulate: boolean): TrendsStudyScope | TrendsDraft | null {
    const terms = ranking ? [] : mode === 'comparison' ? [term.trim(), second.trim()] : [term.trim()];
    if (terms.some(item => !item) || ((graph || ranking) && !geo)
        || (graph && (!start || !end || end < start || end > latestMonth)) || (ranking && !day)) return null;
    if (!simulate) return canCheck ? {source: 'trends', term: terms[0], start, end, geography: 'TR'} : null;
    return {source: 'trends_simulation', mode, terms, geography: graph || ranking ? geo || null : null,
      start_month: graph ? start : null, end_month: graph ? end : null, day: ranking ? day : null,
      property: graph && property !== 'web' ? property : null, category: graph && category ? category.trim() : null};
  }

  async function action(kind: 'review' | 'official' | 'simulate') {
    if (executing.current || !local || (kind === 'official' && review?.access !== 'ready')) return;
    const scope = buildScope(kind === 'simulate');
    if (!scope) {setError(copy.validation); return;}
    executing.current = true;
    setBusy(true);
    setError('');
    try {
      if (kind === 'review') {
        setReview(await workspaceRequest<Review>('trends-review', {method: 'POST', data: scope}));
        return;
      }
      const current = draft?.source === scope.source ? draft
        : await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: scope.source}});
      const update = await workspaceRequest<Draft>('drafts/' + current.id, {
        method: 'PATCH', data: {scope, version: current.version},
      });
      setDraft(update);
      if (update.access !== 'ready') {
        setReview(previous => previous && {...previous, access: update.access});
        return;
      }
      const run = await workspaceRequest<Run>('runs', {method: 'POST',
        data: {draft_id: update.id, version: update.version, permission: true}});
      router.push('/results/' + run.id);
    } catch (failure) {
      const code = failure instanceof Error ? failure.message : 'backend_unavailable';
      setError(code === 'invalid_input' ? copy.validation : workspaceMessage(workspaceCopy[locale], code));
      if (kind === 'official') setReview(null);
    } finally {
      executing.current = false;
      setBusy(false);
    }
  }

  return <section id="trends-workbench" className="trends-workbench" aria-label={copy.label}>
    <form onSubmit={event => {event.preventDefault(); choose(question);}}>
      <label htmlFor="t1-question">{copy.label}</label>
      <div className="t1-question-row">
        <input id="t1-question" maxLength={280} value={question} required disabled={busy}
          placeholder={copy.placeholder} onChange={event => setQuestion(event.target.value)} />
        <button className="entry-action" type="submit" disabled={busy}>{copy.choose}</button>
      </div>
    </form>
    <div className="t1-example-links" aria-label={copy.examplesLabel}>
      {Object.entries(copy.examples).map(([key, value]) => <button type="button" disabled={busy} key={key}
        className="product-secondary" data-intent={key} onClick={() => choose(value, key as TrendsMode)}>{copy.modes[key as TrendsMode]}</button>)}
      <button type="button" className="product-secondary" disabled={busy} onClick={() => setOpened(true)}>{copy.moreModes}</button>
    </div>
    <p className="t1-availability">{copy.availability}</p>
    {opened && <section className="t1-study-panel" aria-labelledby="t1-scope-heading">
      <h2 id="t1-scope-heading" tabIndex={-1}>{copy.chooseMode}</h2>
      {unsupported && <p className="entry-note">{copy.pendingIntent}</p>}
      {intent.length > 1 && <ul className="t1-intents" aria-label={copy.chooseMode}>
        {intent.map(item => <li key={item}><button type="button" disabled={busy} aria-pressed={mode === item}
          onClick={() => {setMode(item); changed();}} className="product-secondary">{copy.modes[item]}</button></li>)}
      </ul>}
      <fieldset className="t1-fields" disabled={busy}>
        <label htmlFor="t1-mode">{copy.chooseMode}</label>
        <select id="t1-mode" value={mode} onChange={event => {setMode(event.target.value as TrendsMode); changed();}}>
          {modes.map(item => <option value={item} key={item}>{copy.modes[item]}</option>)}
        </select>
        {!ranking && <label>{copy.plainTerm}<input id="t1-term" value={term} maxLength={120}
          onChange={event => {setTerm(event.target.value); changed();}} /></label>}
        {mode === 'comparison' && <label>{copy.compareTerm}<input id="t1-second" value={second} maxLength={120}
          onChange={event => {setSecond(event.target.value); changed();}} /></label>}
        {(ranking || graph) && <label>{copy.geography}
          <select id="t1-geo" value={geo} onChange={event => {setGeo(event.target.value as StudyGeography | ''); changed();}}>
            <option value="">{copy.selectGeo}</option>{(['TR', 'US', 'GB'] as const).map(code => <option key={code} value={code}>{region.of(code)}</option>)}
          </select></label>}
        {graph && <>
          <div className="study-months"><label>{copy.start}<input type="month" id="t1-start" value={start}
            max={latestMonth} onChange={event => {setStart(event.target.value); changed();}} /></label>
            <label>{copy.end}<input type="month" id="t1-end" value={end} min={start || undefined}
              max={latestMonth} onChange={event => {setEnd(event.target.value); changed();}} /></label></div>
          <details className="product-disclosure"><summary>{copy.optionalFilters}</summary>
            <label>{copy.property}<select id="t1-property" value={property} onChange={event => {setProperty(event.target.value as StudyProperty); changed();}}>
              {Object.entries(copy.channels).map(([key, value]) => <option key={key} value={key}>{value}</option>)}
            </select></label>
            <label>{copy.category}<input id="t1-category" placeholder="0-3" value={category} maxLength={30}
              onChange={event => {setCategory(event.target.value); changed();}} /></label>
          </details>
        </>}
        {ranking && <label>{copy.day}<input type="date" id="t1-day" value={day} max={new Date().toISOString().slice(0, 10)}
          onChange={event => {setDay(event.target.value); changed();}} /></label>}
      </fieldset>
      <div className="t1-source">
        <h3>{copy.source}</h3>
        {!ranking && <p><strong>{copy.official}</strong> · {copy.account}</p>}
        <p>{mode === 'series' ? (canCheck ? copy.graphFirst : copy.graphOnly) : mode === 'historical_daily_interest' ? copy.dailyHeld
          : ranking ? copy.rankingHeld : copy.listedHeld}</p>
        {review && <>
          <p className="entry-note" role="status">{review.access === 'ready' ? (review.fictional ? copy.fixtureReady : copy.checked)
            : review.access === 'pending_live_acceptance' ? copy.unverified : workspaceMessage(workspaceCopy[locale], review.access)}</p>
          <details className="product-disclosure"><summary>{copy.advanced}</summary>
            <p>{copy.key} · {review.credential_configured ? copy.yes : copy.no}</p>
            <p>{copy.permit} · {review.scope_approved ? copy.yes : copy.no}</p>
            <p>{copy.summary} · {review.summary_reviewed ? copy.yes : copy.no}</p>
          </details>
        </>}
      </div>
      {local ? <div className="product-actions">
        {canCheck && (review?.access === 'ready'
          ? <button id="t1-run-official" type="button" disabled={busy} className="entry-action" onClick={() => void action('official')}>{review.fictional ? copy.fixtureRun : copy.real}</button>
          : <button id="t1-review" type="button" disabled={busy} className="entry-action" onClick={() => void action('review')}>{copy.check}</button>)}
        <button id="t1-run-simulation" type="button" disabled={busy}
          className={canCheck ? 'product-secondary' : 'entry-action'} onClick={() => void action('simulate')}>{copy.simulate}</button>
      </div> : <p className="entry-note">{copy.readOnly}</p>}
      {busy && <p role="status">{copy.pending}</p>}
      {error && <p className="study-error" role="alert">{error}</p>}
      {graph && local && <p className="entry-boundary"><Link className="entry-link" href="/research?preset=explore">{copy.csv}</Link> · {copy.csvHelp}</p>}
    </section>}
  </section>;
}
