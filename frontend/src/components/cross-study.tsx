'use client';

import {useRef, useState, type FormEvent} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {crossCopy, type CrossResult, type CrossScope} from '@/lib/cross-study';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Draft, type Run} from '@/lib/research-workspace';
import {decodeTrendsCsv, importTrendsCsv, maxTrendsCsvBytes, readExploreLink, TrendsCsvError} from '@/lib/trends-csv';
import {lastWikiDay, matchesWikiResult, wikiCopy, wikiWindowError, type WikiPageviewScope, type WikiPreview} from '@/lib/wiki-pageviews';
import {ResearchResultLayout} from './research-result-layout';
import {TrendPlot} from './trend-plot';

export function CrossStudyForm({initial}: {initial?: Draft}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = crossCopy[language];
  const wiki = wikiCopy[language];
  const router = useRouter();
  const prior = initial?.scope?.source === 'wiki_explore' ? initial.scope : undefined;
  const [draft, setDraft] = useState(initial);
  const [form, setForm] = useState({question: prior?.question ?? '', title: prior?.wiki.title ?? '',
    edition: prior?.wiki.edition ?? language, start: prior?.wiki.start ?? '', end: prior?.wiki.end ?? '', url: prior?.explore.url ?? ''});
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<{identity: WikiPreview; term: string; region: string} | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const latest = lastWikiDay();
  const regionLabel = (region: string) => region === 'worldwide' ? (language === 'tr' ? 'Dünya geneli' : 'Worldwide')
    : new Intl.DisplayNames(language, {type: 'region'}).of(region.split('-')[0]) + (region.includes('-') ? ' (' + region + ')' : '');
  function clearConfirmation() {setError(''); setConfirmed(false); setPreview(null);}
  function change(key: keyof typeof form, value: string) {
    setForm({...form, [key]: value});
    clearConfirmation();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (running.current) return;
    const invalidWindow = wikiWindowError(form.start, form.end, latest);
    if (invalidWindow) {setError(wiki.errors[invalidWindow]); return;}
    running.current = true;
    setError(''); setBusy(true);
    try {
      const bounds = readExploreLink(form.url);
      if (bounds.regions.length !== 1 || form.start < bounds.start || form.end > bounds.end) {
        throw new WorkspaceError('cross_scope_mismatch');
      }
      if (!file) throw new WorkspaceError('file_required');
      if (!/\.csv$/i.test(file.name)) throw new WorkspaceError('csv_file');
      if (file.size > maxTrendsCsvBytes) throw new WorkspaceError('csv_size');
      const bytes = await file.arrayBuffer();
      const parsed = importTrendsCsv(decodeTrendsCsv(bytes), bounds);
      if (parsed.interval !== 'daily') throw new WorkspaceError('cross_daily_required');
      const hasValue = parsed.series[0].points.some(point => point.date >= form.start && point.date <= form.end
        && point.status === 'observed' && point.value !== 0);
      if (!hasValue) throw new WorkspaceError('cross_no_overlap');
      const digest = await crypto.subtle.digest('SHA-256', bytes);
      const sha256 = Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, '0')).join('');
      const scope = {source: 'wiki_explore', question: form.question.trim(),
        wiki: {source: 'wiki_pageviews', title: form.title, edition: form.edition, start: form.start, end: form.end},
        explore: {source: 'explore', url: bounds.url, sha256}};
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: scope.source}});
      setDraft(current);
      if (!preview) {
        const updated = await workspaceRequest<Draft>('drafts/' + current.id, {method: 'PATCH', data: {scope, version: current.version}});
        setDraft(updated);
        const identity = await workspaceRequest<WikiPreview>('drafts/' + updated.id + '/wiki-preview',
          {method: 'POST', data: {version: updated.version}, signal: AbortSignal.timeout(30000)});
        setPreview({identity, term: bounds.term, region: bounds.regions[0]});
        return;
      }
      if (!confirmed) throw new WorkspaceError('permission_required');
      const result = await workspaceRequest<Run>('runs', {method: 'POST', data: {
        draft_id: current.id, version: current.version, permission: true, mapping_confirmed: true,
        csv_base64: btoa(Array.from(new Uint8Array(bytes), byte => String.fromCharCode(byte)).join('')), url: bounds.url,
      }});
      router.push('/results/' + result.id);
    } catch (failure) {
      const code = failure instanceof TrendsCsvError ? 'csv_' + failure.code
        : failure instanceof WorkspaceError ? failure.message : 'invalid_input';
      if (code === 'not_found' || code === 'draft_changed' || code === 'wiki_preview_required') {
        setDraft(undefined); clearConfirmation();
      }
      setError(workspaceMessage(workspaceCopy[language], code));
    } finally {running.current = false; setBusy(false);}
  }

  return <section aria-labelledby="cross-heading">
    <header className="entry-title"><h1 id="cross-heading">{copy.title}</h1><p>{copy.intro}</p></header>
    <form className="study-form" onSubmit={submit}>
      <fieldset disabled={busy}>
        <label htmlFor="cross-question">{copy.question}</label>
        <input id="cross-question" required minLength={5} maxLength={240} value={form.question} onChange={event => change('question', event.target.value)} />
        <label htmlFor="cross-title">{wiki.article}</label>
        <input id="cross-title" required maxLength={200} value={form.title} onChange={event => change('title', event.target.value)} />
        <label htmlFor="cross-edition">{wiki.edition}</label>
        <select id="cross-edition" value={form.edition} onChange={event => change('edition', event.target.value as WikiPageviewScope['edition'])}>
          <option value="tr">{wiki.editions.tr}</option><option value="en">{wiki.editions.en}</option>
        </select>
        <label htmlFor="cross-url">{copy.url}</label>
        <input id="cross-url" required type="url" value={form.url} onChange={event => change('url', event.target.value)} />
        <label htmlFor="cross-file">{copy.file}</label>
        <input id="cross-file" type="file" accept=".csv,text/csv" required onChange={event => {setFile(event.target.files?.[0] ?? null); clearConfirmation();}} />
        <div className="study-months">
          <label>{wiki.start}<input id="cross-start" type="date" required value={form.start} onChange={event => change('start', event.target.value)} /></label>
          <label>{wiki.end}<input id="cross-end" type="date" required value={form.end} onChange={event => change('end', event.target.value)} /></label>
        </div>
        <p>{copy.dateHelp}</p>
        {preview && <div className="entry-note" data-testid="cross-confirmed-mapping">
          <p>Wikipedia · <a href={preview.identity.articles[0].article_url}>{preview.identity.articles[0].title}</a> · {wiki.editions[form.edition]}</p>
          <p>Google Trends Explore · {preview.term} · {regionLabel(preview.region)}</p>
          <p>{copy.wikiUnknown}</p>
          <label className="study-consent"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />{copy.confirm}</label>
        </div>}
        <button className="entry-action" type="submit" disabled={Boolean(preview) && !confirmed}>{preview ? copy.run : copy.preview}</button>
      </fieldset>
      {busy && <p role="status">{wiki.running}</p>}
      {error && <p role="alert" className="study-error">{error}</p>}
    </form>
  </section>;
}

export function CrossStudyResult({scope, data}: {scope: CrossScope; data: CrossResult}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = crossCopy[language];
  const wiki = wikiCopy[language];
  const [active, setActive] = useState(0);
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
    {title: copy.views, points: data.wiki.points, unit: copy.viewUnit, ticks: [4, 3, 2, 1, 0].map(value => value * step)},
    {title: copy.index, points: data.explore, unit: copy.pointUnit, ticks: [100, 75, 50, 25, 0]},
  ];
  const csvRegion = scope.explore.regions[0];
  const geography = csvRegion === 'worldwide' ? (language === 'tr' ? 'Dünya geneli' : 'Worldwide')
    : new Intl.DisplayNames(language, {type: 'region'}).of(csvRegion.split('-')[0]) + (csvRegion.includes('-') ? ' (' + csvRegion + ')' : '');
  const coverage = copy.coverage + ' · ' + number.format(data.paired_days) + ' / ' + number.format(data.explore.length);
  const direction = data.direction === 'same' && data.directions[0] === 'flat' ? 'flatBoth' : data.direction ?? 'unknown';
  return <ResearchResultLayout lead={{id: 'cross-result', questionAsHeading: true, badge: copy.deterministic,
    question: scope.question, answer: copy[direction],
    scope: `${fmt(scope.wiki.start)} – ${fmt(scope.wiki.end)} (UTC) · ${coverage}`}}
    caution={<p>{copy.wikiUnknown} {copy.limit}</p>}
    next={<><p>{copy.follow}</p><Link className="entry-link" href="/research?preset=cross">{copy.title}</Link></>}
    details={<><p>{copy.method}</p>
      <p>{copy.zeros} · {number.format(data.explore_ambiguous_zero)}</p>
      <p>{copy.sha} <code>{scope.explore.sha256}</code></p>
      <p>Wikimedia Analytics · all-access · user · UTC · <time dateTime={data.collected_at}>{fmt(data.collected_at)}</time></p>
      <p><a className="entry-link" href={data.wiki.api_url}>Wikimedia Analytics</a> · <a className="entry-link" href={scope.explore.url}>Google Trends Explore</a></p>
    </>}>
    <p><a className="entry-link" href={data.wiki.article_url}>{data.wiki.title}</a> · {wiki.editions[data.wiki.edition]}
      {' / '}{scope.explore.term} · {geography}</p>
    <label htmlFor="cross-day">{wiki.selectDay} · {fmt(selected.date)}<input id="cross-day" type="range" min={0} max={charts[0].points.length - 1}
      value={active} onChange={event => setActive(event.target.valueAsNumber)} aria-valuetext={fmt(selected.date)} /></label>
    {charts.map((chart, index) => {
      const summary = data.summaries[index];
      const windows = summary.windows;
      const point = chart.points[active];
      return <figure className="product-result-card t1-result-chart" key={chart.title}>
        <figcaption>{chart.title}</figcaption>
        <TrendPlot points={chart.points} activeIndex={active} ticks={chart.ticks} chartLabel={chart.title} formatDate={fmt} formatValue={number.format} />
        <p>{fmt(point.date)} · {point.value === null || (index === 1 && point.value === 0)
          ? (point.status === 'suppressed' ? '<1' : point.value === 0 ? (language === 'tr' ? '0 (belirsiz)' : '0 (ambiguous)') : wiki.missing)
          : `${number.format(point.value)} ${chart.unit}`}</p>
        <p>{copy.available} · {number.format(summary.used)} / {number.format(summary.slots)}
          {summary.peak && ` · ${copy.peak} ${number.format(summary.peak.value)} ${chart.unit} (${fmt(summary.peak.date)})`}</p>
        {windows ? <p>{copy.windows} · {number.format(windows.first.mean)} → {number.format(windows.last.mean)} {chart.unit}.
          {' '}{copy.delta} {number.format(windows.difference)} {chart.unit}
          {windows.relative_percent !== null && ` (${number.format(windows.relative_percent)}%)`}.</p> : <p>{copy.noWindow}</p>}
        <p>{copy.spikes} · {number.format(summary.unusual_count)}
          {summary.unusual.length > 0 && ` · ${summary.unusual.map(item => `${fmt(item.to)} (${number.format(item.difference)} ${chart.unit})`).join(', ')}`}</p>
        {summary.sustained && <p>{copy.sustained} · {copy[summary.sustained.direction]}</p>}
      </figure>;
    })}
  </ResearchResultLayout>;
}
