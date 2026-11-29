'use client';

import {useEffect, useMemo, useRef, useState, type FormEvent} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {crossCopy, type CrossResult, type CrossScope} from '@/lib/cross-study';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Draft, type Run} from '@/lib/research-workspace';
import {decodeTrendsCsv, inspectTrendsCsv, maxTrendsCsvBytes, resolveExploreImport, TrendsCsvError} from '@/lib/trends-csv';
import {firstWikiDay, lastWikiDay, matchesWikiResult, normalizeWikiTitle, validWikiTitle, wikiCopy, wikiSelectedArticles, wikiWindowError,
  type WikiPageviewScope, type WikiPreview, type WikiSelection} from '@/lib/wiki-pageviews';
import {isExploreCountry} from '@/lib/explore-geography';
import type {JourneyScope} from '@/lib/research-journey-scope';
import {ResearchResultLayout, ResultMetrics} from './research-result-layout';
import {ExploreReferenceDetails} from './trends-csv-results';
import {TrendPlot} from './trend-plot';
import {EventAnalystPanel} from './event-analyst';
import {WikiArticleSelection} from './wiki-article-selection';
import {WikiEditBurstStrip} from './wiki-edit-burst';
import {discourseFollowUpHref, liveDiscourseCopy} from '@/lib/live-discourse';

type FilePreview = {bytes: ArrayBuffer; text: string; info: ReturnType<typeof inspectTrendsCsv>};
const countries = Array.from({length: 676}, (_, index) =>
  String.fromCharCode(65 + Math.floor(index / 26), 65 + index % 26)).filter(isExploreCountry);

export function CrossStudyForm({initial, journey, active = true}: {initial?: Draft; journey?: JourneyScope; active?: boolean}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = crossCopy[language];
  const wiki = wikiCopy[language];
  const router = useRouter();
  const prior = initial?.scope?.source === 'wiki_explore' ? initial.scope : undefined;
  const [draft, setDraft] = useState(initial);
  const [form, setForm] = useState({question: prior?.question ?? '', title: prior?.wiki.title ?? '',
    edition: prior?.wiki.edition ?? language, start: prior?.wiki.start ?? '', end: prior?.wiki.end ?? '',
    url: prior?.explore.reference_kind === 'reconstructed' ? '' : prior?.explore.url ?? ''});
  const [file, setFile] = useState<FilePreview | null>(null);
  const [region, setRegion] = useState(prior?.explore.regions[0] ?? '');
  const [attested, setAttested] = useState(false);
  const [preview, setPreview] = useState<{identity: WikiPreview; term: string; region: string} | null>(null);
  const [selection, setSelection] = useState<WikiSelection>({});
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const running = useRef<AbortController | null>(null);
  const fileVersion = useRef(0);
  const latest = lastWikiDay();
  const names = useMemo(() => new Intl.DisplayNames(language, {type: 'region'}), [language]);
  const regionLabel = (code: string) => code === 'worldwide' ? names.of('001') : names.of(code);
  const question = (journey?.question ?? form.question).trim();
  const start = journey?.start ?? form.start;
  const end = journey?.end ?? form.end;
  const article = journey?.article ?? form.title;
  const edition = journey?.edition ?? form.edition;
  const scopeKey = JSON.stringify([active, question, article, edition, start, end]);
  const [currentScope, setCurrentScope] = useState(scopeKey);
  if (currentScope !== scopeKey) {
    setCurrentScope(scopeKey);
    setPreview(null);
    setSelection({});
    setConfirmed(false);
    setError('');
  }
  useEffect(() => () => running.current?.abort(), [scopeKey]);
  const choice = wikiSelectedArticles(preview?.identity ?? null, selection)[0];
  const slot = preview?.identity.slots[0];
  const info = file?.info;
  const sharedEnd = info && info.end < latest ? info.end : latest;
  const lowerLimit = new Date(Date.parse(sharedEnd) - 89 * 86_400_000).toISOString().slice(0, 10);
  const sharedStart = info ? [info.start, lowerLimit, firstWikiDay].sort()[2] : '';
  const overlap = info?.interval === 'daily' && info.usable > 0 && sharedStart < sharedEnd;
  function clearConfirmation() {setError(''); setConfirmed(false); setPreview(null); setSelection({});}
  function change(key: keyof typeof form, value: string) {
    setForm({...form, [key]: value});
    clearConfirmation();
  }
  function dates(first: string, last: string) {
    if (journey) journey.setDates(first, last);
    else setForm({...form, start: first, end: last});
    clearConfirmation();
  }
  function chooseArticle(title: string, edition: WikiPageviewScope['edition']) {
    if (journey) journey.setArticle(title, edition);
    else setForm({...form, title, edition});
    clearConfirmation();
  }
  async function selectFile(selected: File | undefined) {
    const version = ++fileVersion.current;
    setFile(null); setAttested(false); clearConfirmation();
    if (!selected) return;
    try {
      if (!/\.csv$/i.test(selected.name)) throw new TrendsCsvError('file');
      if (selected.size > maxTrendsCsvBytes) throw new TrendsCsvError('size');
      const bytes = await selected.arrayBuffer();
      const text = decodeTrendsCsv(bytes);
      const metadata = inspectTrendsCsv(text);
      if (fileVersion.current === version) setFile({bytes, text, info: metadata});
    } catch (failure) {
      if (fileVersion.current === version) setError(failure instanceof TrendsCsvError ? 'csv_' + failure.code : 'csv_file');
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (running.current || !active || (preview && (!choice || !confirmed))) return;
    const controller = new AbortController();
    running.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(55000)]);
    setError(''); setBusy(true);
    try {
      if (!file) throw new WorkspaceError('file_required');
      const title = normalizeWikiTitle(article);
      if (!validWikiTitle(title)) throw new WorkspaceError('wiki_title_required');
      const {bytes, text, info} = file;
      if (info.interval !== 'daily') throw new WorkspaceError('cross_daily_required');
      if (info.regions && info.regions.length !== 1) throw new WorkspaceError('cross_scope_mismatch');
      const declared = info.regions === null;
      const geography = info.regions?.[0] ?? region;
      if (!geography || declared && !attested) throw new WorkspaceError('csv_geography_required');
      const {scope: bounds, data: parsed} = resolveExploreImport(text, {
        url: form.url, declaredRegion: declared ? geography : undefined,
      });
      if (bounds.regions.length !== 1 || bounds.regions[0] !== geography) throw new TrendsCsvError('geography_mismatch');
      const invalidWindow = wikiWindowError(start, end, latest);
      if (invalidWindow) {setError('wiki_date_' + invalidWindow); return;}
      if (start < info.start || end > info.end) throw new WorkspaceError('cross_csv_dates');
      if (start < bounds.start || end > bounds.end) throw new TrendsCsvError('date_mismatch');
      const hasValue = parsed.series[0].points.some(point => point.date >= start && point.date <= end
        && point.status === 'observed' && point.value !== 0);
      if (!hasValue) throw new WorkspaceError('cross_no_overlap');
      const digest = await crypto.subtle.digest('SHA-256', bytes);
      const sha256 = Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, '0')).join('');
      if (controller.signal.aborted) return;
      const scope = {source: 'wiki_explore', ...(question && {question}),
        wiki: {source: 'wiki_pageviews', title, edition, start, end},
        explore: {source: 'explore', ...bounds, sha256}};
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: scope.source}, signal});
      if (controller.signal.aborted) return;
      setDraft(current);
      if (!preview) {
        const updated = await workspaceRequest<Draft>('drafts/' + current.id, {method: 'PATCH', data: {scope, version: current.version}, signal});
        if (controller.signal.aborted) return;
        setDraft(updated);
        const identity = await workspaceRequest<WikiPreview>('drafts/' + updated.id + '/wiki-preview',
          {method: 'POST', data: {version: updated.version}, signal});
        if (controller.signal.aborted) return;
        setConfirmed(false);
        setPreview({identity, term: bounds.term, region: bounds.regions[0]});
        return;
      }
      if (!preview.identity.articles.length) {
        const accepted = await workspaceRequest<WikiPreview>('drafts/' + current.id + '/wiki-preview',
          {method: 'POST', data: {version: current.version, selection}, signal});
        if (controller.signal.aborted) return;
        if (accepted.articles.length !== 1 || accepted.articles[0].page_id !== choice.page_id ||
            accepted.articles[0].article_url !== choice.article_url) throw new WorkspaceError('wiki_candidate_invalid');
      }
      const result = await workspaceRequest<Run>('runs', {method: 'POST', signal, data: {
        draft_id: current.id, version: current.version, permission: true, mapping_confirmed: true,
        csv_base64: btoa(Array.from(new Uint8Array(bytes), byte => String.fromCharCode(byte)).join('')), csv_scope: bounds,
      }});
      if (!controller.signal.aborted) {
        router.push('/results/' + result.id);
        journey?.finishQuestion?.();
      }
    } catch (failure) {
      if (controller.signal.aborted) return;
      const code = failure instanceof TrendsCsvError ? 'csv_' + failure.code
        : failure instanceof WorkspaceError ? failure.message : 'invalid_input';
      if (['not_found', 'draft_changed', 'cross_mapping_required', 'wiki_preview_required', 'wiki_candidate_invalid'].includes(code)) {
        setDraft(undefined); clearConfirmation();
      }
      setError(code);
    } finally {running.current = null; setBusy(false);}
  }

  return <section aria-labelledby="cross-heading">
    <header className="entry-title">{journey ? <h2 id="cross-heading">{copy.title}</h2> : <h1 id="cross-heading">{copy.title}</h1>}<p>{copy.intro}</p></header>
    <form className="study-form" noValidate onSubmit={submit}>
      <fieldset disabled={busy}>
        {!journey && <><label htmlFor="cross-question">{copy.question}</label>
          <input id="cross-question" maxLength={240} value={form.question} onChange={event => change('question', event.target.value)} /></>}
        <label htmlFor="cross-title">{wiki.article}</label>
        <input id="cross-title" required maxLength={200} value={article} aria-invalid={error === 'wiki_title_required' || slot?.status === 'not_found'}
          aria-describedby={slot && slot.status !== 'resolved' ? 'cross-title-resolution' : undefined}
          onChange={event => chooseArticle(event.target.value, edition)} />
        {error === 'wiki_title_required' && <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[language], error)}</p>}
        <WikiArticleSelection slot={slot?.status === 'resolved' ? undefined : slot} fieldId="cross-title" selected={selection.title}
          onSelect={id => {setSelection({title: id}); setConfirmed(false); setError('');}} />
        <label htmlFor="cross-edition">{wiki.edition}</label>
        <select id="cross-edition" value={edition} onChange={event => chooseArticle(article, event.target.value as WikiPageviewScope['edition'])}>
          <option value="tr">{wiki.editions.tr}</option><option value="en">{wiki.editions.en}</option>
        </select>
        <label htmlFor="cross-file">{copy.file}</label>
        <input id="cross-file" type="file" accept=".csv,text/csv" required onChange={event => void selectFile(event.target.files?.[0])} />
        {info && <div className="entry-note" data-testid="cross-csv-metadata">
          <strong>{copy.actualScope}</strong>
          <p>{info.term} · {info.regions?.map(regionLabel).join(' / ') ||
            (region && attested ? regionLabel(region) + ' · ' + copy.geographySource : copy.geographyMissing)}</p>
          <p>{info.start} – {info.end} · {copy.cadence[info.interval]} · {info.usable}/{info.observations} · 0–100</p>
        </div>}
        {info?.regions === null && <>
          <label htmlFor="cross-country">{copy.declaredRegion}</label>
          <select id="cross-country" value={region} onChange={event => {setRegion(event.target.value); setAttested(false); clearConfirmation();}}>
            <option value="">{copy.chooseRegion}</option>
            {[...countries].sort((a, b) => (regionLabel(a) ?? a).localeCompare(regionLabel(b) ?? b, language)).map(code =>
              <option key={code} value={code}>{regionLabel(code)}</option>)}
          </select>
          <label className="study-consent"><input id="cross-attest" type="checkbox" checked={attested} onChange={event => {
            setAttested(event.target.checked); clearConfirmation();
          }} />{copy.regionAttestation}</label>
        </>}
        <details className="product-disclosure" open={form.url ? true : undefined}>
          <summary>{copy.url}</summary>
          <input id="cross-url" aria-label={copy.url} type="url" value={form.url} onChange={event => change('url', event.target.value)} />
          <p>{copy.originalHelp}</p>
          {form.url && <button type="button" className="product-secondary" onClick={() => change('url', '')}>{copy.resetLink}</button>}
        </details>
        <div className="study-months">
          <label>{wiki.start}<input id="cross-start" type="date" required value={start} onChange={event => dates(event.target.value, end)} /></label>
          <label>{wiki.end}<input id="cross-end" type="date" required value={end} onChange={event => dates(start, event.target.value)} /></label>
        </div>
        <p>{copy.dateHelp}</p>
        {info && <p data-testid="cross-overlap">{overlap ? `${copy.dateRange} · ${sharedStart} – ${sharedEnd} (UTC)` : copy.noOverlap}
          {overlap && <button type="button" className="product-secondary" onClick={() => dates(sharedStart, sharedEnd)}>{copy.useDates}</button>}</p>}
        {preview && choice && <div className="entry-note" data-testid="cross-confirmed-mapping">
          <p>Wikipedia · <a href={choice.article_url}>{choice.title}</a> · {wiki.editions[edition]}</p>
          <p>Google Trends Explore · {preview.term} · {regionLabel(preview.region)}</p>
          <p>{copy.wikiUnknown}</p>
          <label className="study-consent"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />{copy.confirm}</label>
        </div>}
        <button className="entry-action" type="submit" disabled={Boolean(preview) && (!choice || !confirmed)}>{choice ? copy.run : copy.preview}</button>
      </fieldset>
      {busy && <p role="status">{wiki.running}</p>}
      {error && error !== 'wiki_title_required' && <p role="alert" className="study-error">{error.startsWith('wiki_date_')
        ? wiki.errors[error.slice(10) as keyof typeof wiki.errors] : workspaceMessage(workspaceCopy[language], error)}</p>}
    </form>
  </section>;
}

export function CrossStudyResult({runId, scope, data}: {runId: string; scope: CrossScope; data: CrossResult}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = crossCopy[language];
  const wiki = wikiCopy[language];
  const [active, setActive] = useState(0);
  const [trigger, setTrigger] = useState<{date: string; seriesLabel?: string; nonce: number} | null>(null);
  const selected = data.wiki.points[active];
  if (!matchesWikiResult(scope.wiki, data.wiki) || !selected || data.explore.length !== data.wiki.points.length
      || data.explore.some((item, index) => item.date !== data.wiki.points[index].date)) {
    return <p role="alert">{workspaceCopy[language].errors.invalid_response}</p>;
  }
  const number = new Intl.NumberFormat(language, {maximumFractionDigits: 2});
  const date = new Intl.DateTimeFormat(language, {dateStyle: 'medium', timeZone: 'UTC'});
  const fmt = (value: string) => date.format(new Date(value));
  const step = Math.max(1, Math.ceil(data.wiki.summary.peak_views / 4));
  const charts = [
    {
      title: copy.views,
      points: data.wiki.points,
      unit: copy.viewUnit,
      ticks: [4, 3, 2, 1, 0].map(value => value * step),
      anomalies: (data.anomalies ?? []).filter(a => a.series_label !== 'Google Trends Explore'),
    },
    {
      title: copy.index,
      points: data.explore,
      unit: copy.pointUnit,
      ticks: [100, 75, 50, 25, 0],
      anomalies: (data.anomalies ?? []).filter(a => a.series_label === 'Google Trends Explore'),
    },
  ];
  const csvRegion = scope.explore.regions[0];
  const geography = csvRegion === 'worldwide' ? (language === 'tr' ? 'Dünya geneli' : 'Worldwide')
    : new Intl.DisplayNames(language, {type: 'region'}).of(csvRegion.split('-')[0]) + (csvRegion.includes('-') ? ' (' + csvRegion + ')' : '');
  const bothDirections = data.directions[0] === 'rising'
    ? language === 'tr' ? 'Her iki ölçümün son hafta ortalaması ilk haftadan yüksekti.' : 'Both measures averaged higher in the last week than in the first.'
    : data.directions[0] === 'falling'
      ? language === 'tr' ? 'Her iki ölçümün son hafta ortalaması ilk haftadan düşüktü.' : 'Both measures averaged lower in the last week than in the first.'
      : copy.flatBoth;
  const answer = data.direction === 'same' ? bothDirections : data.direction === 'different'
    ? language === 'tr' ? 'İlk haftadan son haftaya arama ilgisi ve sayfa görüntülemeleri farklı yönlerde değişti.'
      : 'Search interest and pageviews changed in different directions between the first and last weeks.'
    : copy.unknown;
  return <ResearchResultLayout className="measured-result" lead={{id: 'cross-result', questionAsHeading: true, badge: copy.deterministic,
    question: scope.question || copy.defaultQuestion.replace('{term}', () => scope.explore.term).replace('{article}', () => data.wiki.title),
    answer,
    scope: `${fmt(scope.wiki.start)} – ${fmt(scope.wiki.end)}`}}
    measurementNote={<><p>{copy.limit}</p><p>{copy.wikiUnknown}</p></>}
    next={<><p>{copy.follow}</p><Link className="entry-link" href="/research?preset=cross">{copy.title}</Link></>}
    statistics={<>{charts.map((chart, index) => {
      const summary = data.summaries[index];
      const windows = summary.windows;
      return <section key={chart.title}>
        <h3>{chart.title}</h3>
        <p>{copy.available} · {number.format(summary.used)} / {number.format(summary.slots)}</p>
        {windows ? <p>{copy.windows} · {number.format(windows.first.mean)} → {number.format(windows.last.mean)} {chart.unit}.
          {' '}{copy.delta} {number.format(windows.difference)} {chart.unit}
          {windows.relative_percent !== null && ` (${number.format(windows.relative_percent)}%)`}.</p> : <p>{copy.noWindow}</p>}
        <p>{copy.spikes} · {number.format(summary.unusual_count)}
          {summary.unusual.length > 0 && ` · ${summary.unusual.map(item => `${fmt(item.to)} (${number.format(item.difference)} ${chart.unit})`).join(', ')}`}</p>
        {summary.sustained && <p>{copy.sustained} · {copy[summary.sustained.direction]}</p>}
      </section>;
    })}<p>{copy.coverage} · {number.format(data.paired_days)} / {number.format(data.explore.length)}</p></>}
    details={<><p>{copy.method}</p>
      <p>{copy.zeros} · {number.format(data.explore_ambiguous_zero)}</p>
      <p>{copy.sha} <code>{scope.explore.sha256}</code></p>
      <p><a className="entry-link" href={data.wiki.article_url}>{data.wiki.title}</a> · {wiki.editions[data.wiki.edition]}</p>
      {scope.explore.geography_source === 'owner_confirmed' && <p>{copy.geographySource}</p>}
      <p>Wikimedia Analytics · all-access · user · UTC · <time dateTime={data.collected_at}>{fmt(data.collected_at)}</time></p>
      <p><a className="entry-link" href={data.wiki.api_url}>Wikimedia Analytics</a></p>
      <ExploreReferenceDetails url={scope.explore.url} kind={scope.explore.reference_kind} />
    </>}>
    <ResultMetrics items={charts.flatMap((chart, index) => {
        const peak = data.summaries[index].peak;
        return peak ? [{label: `${chart.title} · ${copy.peak}`, value: `${number.format(peak.value)} ${chart.unit}`, note: fmt(peak.date)}] : [];
    })} />
    <label htmlFor="cross-day">{wiki.selectDay} · {fmt(selected.date)}<input id="cross-day" type="range" min={0} max={charts[0].points.length - 1}
      value={active} onChange={event => setActive(event.target.valueAsNumber)} aria-valuetext={fmt(selected.date)} /></label>
    {charts.map((chart, index) => {
      const point = chart.points[active];
      return <figure className="product-result-card t1-result-chart" key={chart.title}>
        <figcaption>{chart.title}</figcaption>
        <p className="result-chart-note">{index === 0 ? `${data.wiki.title} · ${wiki.editions[data.wiki.edition]}`
          : `${scope.explore.term} · ${geography}`}</p>
        <TrendPlot points={chart.points} activeIndex={active} onSelect={setActive}
          anomalies={chart.anomalies}
          onAnomalyClick={(anomaly, idx) => {
            setActive(idx);
            setTrigger(prev => ({date: anomaly.date, seriesLabel: anomaly.series_label, nonce: (prev?.nonce ?? 0) + 1}));
          }}
          ticks={chart.ticks} chartLabel={chart.title} formatDate={fmt} formatValue={number.format} />
        <p className="result-chart-selection" role="status">{fmt(point.date)} · {point.value === null || (index === 1 && point.value === 0)
          ? (point.status === 'suppressed' ? '<1' : point.value === 0 ? (language === 'tr' ? '0 (belirsiz)' : '0 (ambiguous)') : wiki.missing)
          : `${number.format(point.value)} ${chart.unit}`}</p>
      </figure>;
    })}
    <WikiEditBurstStrip
      activity={data.wiki.edit_activity}
      articleTitle={data.wiki.title}
      activeDate={selected.date}
      onSelectDate={iso => {
        const idx = data.wiki.points.findIndex(p => p.date.slice(0, 10) === iso);
        if (idx >= 0) setActive(idx);
      }}
    />
    <EventAnalystPanel
      runId={runId}
      activeDate={selected.date}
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
        <strong>{liveDiscourseCopy[language].followUpButton}</strong>
        <p className="result-chart-note">{liveDiscourseCopy[language].followUpHint}</p>
      </div>
      <Link className="entry-action" href={discourseFollowUpHref(scope.explore.term, data.wiki.edition, data.wiki.title)}>
        {liveDiscourseCopy[language].run}
      </Link>
    </aside>
  </ResearchResultLayout>;
}
