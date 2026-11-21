'use client';

import {useMemo, useRef, useState, type FormEvent} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {crossCopy, type CrossResult, type CrossScope} from '@/lib/cross-study';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Draft, type Run} from '@/lib/research-workspace';
import {buildExploreLink, decodeTrendsCsv, importTrendsCsv, inspectTrendsCsv, maxTrendsCsvBytes, readExploreLink, TrendsCsvError} from '@/lib/trends-csv';
import {firstWikiDay, lastWikiDay, matchesWikiResult, normalizeWikiTitle, wikiCopy, wikiWindowError, type WikiPageviewScope, type WikiPreview} from '@/lib/wiki-pageviews';
import {isExploreCountry} from '@/lib/explore-geography';
import type {JourneyScope} from '@/lib/research-journey-scope';
import {ResearchResultLayout} from './research-result-layout';
import {TrendPlot} from './trend-plot';

type FilePreview = {bytes: ArrayBuffer; text: string; info: ReturnType<typeof inspectTrendsCsv>};
const countries = Array.from({length: 676}, (_, index) =>
  String.fromCharCode(65 + Math.floor(index / 26), 65 + index % 26)).filter(isExploreCountry);

export function CrossStudyForm({initial, journey}: {initial?: Draft; journey?: JourneyScope}) {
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
  const [preview, setPreview] = useState<{identity: WikiPreview; term: string; region: string; question: string;
    start: string; end: string; edition: WikiPageviewScope['edition']} | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const fileVersion = useRef(0);
  const latest = lastWikiDay();
  const names = useMemo(() => new Intl.DisplayNames(language, {type: 'region'}), [language]);
  const regionLabel = (code: string) => code === 'worldwide' ? names.of('001') : names.of(code);
  const question = (journey?.question ?? form.question).trim();
  const start = journey?.start ?? form.start;
  const end = journey?.end ?? form.end;
  const article = journey?.article ?? form.title;
  const edition = journey?.edition ?? form.edition;
  const verified = preview?.question === question && preview.start === start && preview.end === end && preview.edition === edition
    && preview.identity.articles[0].requested_title === normalizeWikiTitle(article) ? preview : null;
  const info = file?.info;
  const sharedEnd = info && info.end < latest ? info.end : latest;
  const lowerLimit = new Date(Date.parse(sharedEnd) - 89 * 86_400_000).toISOString().slice(0, 10);
  const sharedStart = info ? [info.start, lowerLimit, firstWikiDay].sort()[2] : '';
  const overlap = info?.interval === 'daily' && info.usable > 0 && sharedStart < sharedEnd;
  function clearConfirmation() {setError(''); setConfirmed(false); setPreview(null);}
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
    if (running.current) return;
    running.current = true;
    setError(''); setBusy(true);
    try {
      if (!file) throw new WorkspaceError('file_required');
      if (!question) throw new WorkspaceError('question_required');
      const title = normalizeWikiTitle(article);
      if (!title || title === '.' || title === '..' || /[#<>\[\]{}|\p{C}]|:\/\//u.test(title)) throw new WorkspaceError('wiki_title_required');
      const {bytes, text, info} = file;
      if (info.interval !== 'daily') throw new WorkspaceError('cross_daily_required');
      if (info.regions && info.regions.length !== 1) throw new WorkspaceError('cross_scope_mismatch');
      const declared = info.regions === null;
      const geography = info.regions?.[0] ?? region;
      if (!geography || declared && !attested) throw new WorkspaceError('csv_geography_required');
      const original = form.url.trim();
      const reference_kind = original ? 'original' : 'reconstructed';
      const bounds = readExploreLink(original || buildExploreLink({term: info.term, start: info.start, end: info.end, region: geography, language}));
      if (bounds.regions.length !== 1 || bounds.regions[0] !== geography) throw new TrendsCsvError('geography_mismatch');
      const parsed = importTrendsCsv(text, bounds, {allowUnlabelledGeography: declared});
      const invalidWindow = wikiWindowError(start, end, latest);
      if (invalidWindow) {setError('wiki_date_' + invalidWindow); return;}
      if (start < info.start || end > info.end) throw new WorkspaceError('cross_csv_dates');
      if (start < bounds.start || end > bounds.end) throw new TrendsCsvError('date_mismatch');
      const hasValue = parsed.series[0].points.some(point => point.date >= start && point.date <= end
        && point.status === 'observed' && point.value !== 0);
      if (!hasValue) throw new WorkspaceError('cross_no_overlap');
      const digest = await crypto.subtle.digest('SHA-256', bytes);
      const sha256 = Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, '0')).join('');
      const scope = {source: 'wiki_explore', question,
        wiki: {source: 'wiki_pageviews', title, edition, start, end},
        explore: {source: 'explore', url: bounds.url, sha256, reference_kind, geography_source: declared ? 'owner_confirmed' : 'file'}};
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: scope.source}});
      setDraft(current);
      if (!verified) {
        const updated = await workspaceRequest<Draft>('drafts/' + current.id, {method: 'PATCH', data: {scope, version: current.version}});
        setDraft(updated);
        const identity = await workspaceRequest<WikiPreview>('drafts/' + updated.id + '/wiki-preview',
          {method: 'POST', data: {version: updated.version}, signal: AbortSignal.timeout(30000)});
        setConfirmed(false);
        setPreview({identity, term: bounds.term, region: bounds.regions[0], question, start, end, edition});
        return;
      }
      if (!confirmed) throw new WorkspaceError('permission_required');
      const result = await workspaceRequest<Run>('runs', {method: 'POST', data: {
        draft_id: current.id, version: current.version, permission: true, mapping_confirmed: true,
        csv_base64: btoa(Array.from(new Uint8Array(bytes), byte => String.fromCharCode(byte)).join('')), url: bounds.url, reference_kind,
        ...(declared ? {allow_unlabelled_geography: true} : {}),
      }});
      router.push('/results/' + result.id);
    } catch (failure) {
      const code = failure instanceof TrendsCsvError ? 'csv_' + failure.code
        : failure instanceof WorkspaceError ? failure.message : 'invalid_input';
      if (code === 'not_found' || code === 'draft_changed' || code === 'cross_mapping_required') {
        setDraft(undefined); clearConfirmation();
      }
      setError(code);
    } finally {running.current = false; setBusy(false);}
  }

  return <section aria-labelledby="cross-heading">
    <header className="entry-title">{journey ? <h2 id="cross-heading">{copy.title}</h2> : <h1 id="cross-heading">{copy.title}</h1>}<p>{copy.intro}</p></header>
    <form className="study-form" noValidate onSubmit={submit}>
      <fieldset disabled={busy}>
        {!journey && <><label htmlFor="cross-question">{copy.question}</label>
          <input id="cross-question" required maxLength={240} value={form.question} onChange={event => change('question', event.target.value)} /></>}
        <label htmlFor="cross-title">{wiki.article}</label>
        <input id="cross-title" required maxLength={200} value={article} onChange={event => chooseArticle(event.target.value, edition)} />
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
        {verified && <div className="entry-note" data-testid="cross-confirmed-mapping">
          <p>Wikipedia · <a href={verified.identity.articles[0].article_url}>{verified.identity.articles[0].title}</a> · {wiki.editions[edition]}</p>
          <p>Google Trends Explore · {verified.term} · {regionLabel(verified.region)}</p>
          <p>{copy.wikiUnknown}</p>
          <label className="study-consent"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />{copy.confirm}</label>
        </div>}
        <button className="entry-action" type="submit" disabled={Boolean(verified) && !confirmed}>{verified ? copy.run : copy.preview}</button>
      </fieldset>
      {busy && <p role="status">{wiki.running}</p>}
      {error && <p role="alert" className="study-error">{error.startsWith('wiki_date_')
        ? wiki.errors[error.slice(10) as keyof typeof wiki.errors] : workspaceMessage(workspaceCopy[language], error)}</p>}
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
      <p><a className="entry-link" href={data.wiki.api_url}>Wikimedia Analytics</a> · <a className="entry-link" href={scope.explore.url}>
        {scope.explore.reference_kind === 'reconstructed' ? copy.reconstructedReference : 'Google Trends Explore'}</a></p>
    </>}>
    <p><a className="entry-link" href={data.wiki.article_url}>{data.wiki.title}</a> · {wiki.editions[data.wiki.edition]}
      {' / '}{scope.explore.term} · {geography}</p>
    {scope.explore.geography_source === 'owner_confirmed' && <p>{copy.geographySource}</p>}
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
