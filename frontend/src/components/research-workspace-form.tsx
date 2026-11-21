'use client';

import {useEffect, useState} from 'react';
import {useLocale, useTranslations} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {decodeTrendsCsv, importTrendsCsv, maxTrendsCsvBytes, readExploreLink, TrendsCsvError} from '@/lib/trends-csv';
import {latestCompletedMonth, trendsMonthError, validTrendsTerm} from '@/lib/trends-study';
import {trendsStudyCopy} from '@/lib/trends-study-copy';
import {TextStudyForm} from './text-study';
import {TrendsWorkbench} from './trends-workbench';
import {WikiPageviewsForm} from './wiki-pageviews';
import {CrossStudyForm} from './cross-study';
import {
  WorkspaceError, workspaceMessage, workspaceRequest,
  type Draft, type Run, type SimulationDraft, type WorkspaceCopy, type WorkspaceSource,
} from '@/lib/research-workspace';

type Preview = ReturnType<typeof readExploreLink>;
type FilePreview = {bytes: Uint8Array; sha256: string};
const defaultLink = 'https://trends.google.com/trends/explore?date=2026-09-01%202026-10-31&geo=TR&q=yapay%20zeka';

export function ResearchWorkspaceForm({source, draftId, copy, preparedCivil = false}: {
  source?: WorkspaceSource; draftId?: string; copy: WorkspaceCopy; preparedCivil?: boolean;
}) {
  const t = useTranslations('TopicResearch.importedTrends.errors');
  const locale = useLocale();
  const router = useRouter();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [url, setUrl] = useState(source === 'explore' ? defaultLink : '');
  const [preview, setPreview] = useState<Preview | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [prepared, setPrepared] = useState<FilePreview | null>(null);
  const [term, setTerm] = useState(source === 'simulation' ? 'community services' : '');
  const [content, setContent] = useState<SimulationDraft['content']>('mixed');
  const [mode, setMode] = useState<SimulationDraft['mode']>('topic');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [permission, setPermission] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!draftId) return;
    const controller = new AbortController();
    workspaceRequest<Draft>('drafts/' + draftId, {method: 'GET', signal: controller.signal}).then(value => {
      if (controller.signal.aborted) return;
      setDraft(value);
      if (value.scope?.source === 'explore') {
        setUrl(value.scope.url);
        try {setPreview(readExploreLink(value.scope.url));} catch {setError('csv_scope');}
      }
      if (value.scope?.source === 'trends') {
        setTerm(value.scope.term); setStart(value.scope.start); setEnd(value.scope.end);
      }
      if (value.scope?.source === 'simulation') {
        setTerm(value.scope.term); setContent(value.scope.content); setMode(value.scope.mode);
      }
    }).catch(failure => {if (!controller.signal.aborted) setError(failure.message);});
    return () => controller.abort();
  }, [draftId]);
  const selected = draft?.source ?? source;
  const csv = selected === 'explore';
  const simulation = selected === 'simulation';
  if (!selected) return <p role={error ? 'alert' : 'status'}>{error ? workspaceMessage(copy, error) : copy.opening}</p>;
  if (selected === 'text') return <TextStudyForm key={draft?.id} initial={draft ?? undefined} preparedCivil={preparedCivil} />;
  if (selected === 'wiki_pageviews') return <WikiPageviewsForm key={draft?.id} initial={draft ?? undefined} />;
  if (selected === 'wiki_explore') return <CrossStudyForm key={draft?.id} initial={draft ?? undefined} />;
  if (selected === 'trends_simulation' || selected === 'trends_related') {
    return <TrendsWorkbench key={draft?.id} local initial={draft ?? undefined} expanded />;
  }

  const lastCompleteMonth = latestCompletedMonth();
  const scopeErrors = trendsStudyCopy[locale === 'tr' ? 'tr' : 'en'].scopeErrors;
  function markChanged() {
    setError(null);
    setPermission(false);
  }
  function checkLink() {
    setPrepared(null);
    setError(null);
    try {setPreview(readExploreLink(url));}
    catch (failure) {setPreview(null); setError(failure instanceof TrendsCsvError ? 'csv_' + failure.code : 'csv_link');}
  }
  async function prepareFile() {
    if (!file || !preview) throw new WorkspaceError('file_required');
    if (!/\.csv$/i.test(file.name)) throw new WorkspaceError('csv_file');
    if (file.size > maxTrendsCsvBytes) throw new WorkspaceError('csv_size');
    const bytes = await file.arrayBuffer();
    importTrendsCsv(decodeTrendsCsv(bytes), preview);
    const digest = await crypto.subtle.digest('SHA-256', bytes);
    return {bytes: new Uint8Array(bytes), sha256: Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, '0')).join('')};
  }
  async function submit(execute: boolean) {
    if (saving) return;
    setError(null);
    if (selected === 'trends') {
      const validation = validTrendsTerm(term.trim(), true) ? trendsMonthError(start, end) : 'invalid_term';
      if (validation) {setError(validation); return;}
    }
    setSaving(true);
    try {
      if (execute && !permission && !simulation) throw new WorkspaceError('permission_required');
      if (csv && !preview) throw new WorkspaceError('csv_link');
      const input = csv ? prepared ?? await prepareFile() : null;
      const scope = input && preview ? {source: 'explore', url: preview.url, sha256: input.sha256}
        : simulation ? {source: 'simulation', term, content, mode} : {source: 'trends', term: term.trim(), start, end, geography: 'TR'};
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: selected}});
      setDraft(current);
      if (!draftId) window.history.replaceState(null, '', `/${locale}/research/${current.id}`);
      const updated = await workspaceRequest<Draft>('drafts/' + current.id, {
        method: 'PATCH', data: {version: current.version, scope},
      });
      setDraft(updated);
      if (updated.scope?.source === 'trends' || updated.scope?.source === 'simulation') setTerm(updated.scope.term);
      if (input) setPrepared(input);
      if (!execute) return;
      if (updated.access !== 'ready') throw new WorkspaceError(updated.access);
      const result = await workspaceRequest<Run>('runs', {method: 'POST', data: {
        draft_id: updated.id, version: updated.version, permission: simulation || permission,
        ...(input && preview ? {csv_base64: btoa(Array.from(input.bytes, byte => String.fromCharCode(byte)).join('')), url: preview.url} : {}),
      }});
      router.push('/results/' + result.id);
    } catch (failure) {
      setError(failure instanceof TrendsCsvError ? 'csv_' + failure.code : failure instanceof WorkspaceError ? failure.message : 'invalid_input');
    } finally {
      setSaving(false);
    }
  }

  const savedScope = draft?.scope;
  const officialScopeMatches = savedScope?.source === 'trends' && savedScope.term === term && savedScope.start === start && savedScope.end === end;
  const access = officialScopeMatches ? draft!.access : null;
  const regionNames = new Intl.DisplayNames(locale, {type: 'region'});
  const csvError = error?.match(/^csv_(link|scope|file|encoding|format|structure|metadata|periods|values|size|parser)$/)?.[1] as TrendsCsvError['code'] | undefined;
  return <section id="topic-research" aria-labelledby="workspace-heading">
    {draftId && <Link className="entry-link entry-back" href={simulation ? '/lab?preset=community' : '/research?question=interest'}>← {simulation ? copy.simulation.title : copy.back}</Link>}
    <header className="entry-title"><h1 id="workspace-heading">{simulation ? copy.simulation.title : copy.configure}</h1>
      <p>{simulation ? copy.simulation.intro : csv ? copy.linkHelp : draft?.fictional ? copy.fixtureHelp : access === 'ready' ? copy.ready : copy.pending}</p>
      {selected === 'trends' && <Link className="entry-link" href="/research?preset=explore">{copy.csvAlternative} →</Link>}
    </header>
    <form className="study-form" noValidate={selected === 'trends'} onSubmit={event => {event.preventDefault(); void submit(csv || simulation || access === 'ready');}}>
      <fieldset disabled={saving}>
        {csv ? <>
          <label htmlFor="study-link">{copy.link}</label>
          <div className="study-inline">
            <input id="study-link" type="url" required value={url} maxLength={2048}
              onChange={event => {setUrl(event.target.value); setPreview(null); setPrepared(null); markChanged();}} />
            <button type="button" className="product-secondary" onClick={checkLink}>{copy.checkLink}</button>
          </div>
          {preview && <dl className="study-preview" aria-live="polite">
            <div><dt>{copy.term}</dt><dd>{preview.term}</dd></div>
            <div><dt>{copy.country}</dt><dd>{preview.regions.map(region => region === 'worldwide' ? regionNames.of('001') : regionNames.of(region)).join(' / ')}</dd></div>
            <div><dt>{copy.scope}</dt><dd>{preview.start} – {preview.end}</dd></div>
          </dl>}
          <label htmlFor="study-file">{copy.file}</label>
          <input id="study-file" type="file" accept=".csv,text/csv" aria-describedby="file-help"
            onChange={event => {setFile(event.target.files?.[0] ?? null); setPrepared(null); markChanged();}} />
          <p id="file-help">{!file && savedScope?.source === 'explore' ? copy.noFile : copy.fileHelp}</p>
        </> : simulation ? <>
          <label htmlFor="simulation-example">{copy.simulation.examples}</label>
          <select id="simulation-example" value={term === 'community services' ? (content === 'posts' ? 'posts' : content === 'mixed' ? 'mixed' : 'custom') : term === 'public gardens' && content === 'mixed' ? 'empty' : 'custom'}
            onChange={event => {
              const example = event.target.value;
              if (example === 'custom') return;
              setTerm(example === 'empty' ? 'public gardens' : 'community services');
              setContent(example === 'posts' ? 'posts' : 'mixed'); markChanged();
            }}>
            {(['mixed', 'posts', 'empty', 'custom'] as const).map(example => <option key={example} value={example} disabled={example === 'custom'}>{copy.simulation[example]}</option>)}
          </select>
          <label htmlFor="study-term">{copy.simulation.filter}</label>
          <input id="study-term" required minLength={2} maxLength={120} value={term} onChange={event => {setTerm(event.target.value); markChanged();}} />
          <div className="study-months">
            <label>{copy.simulation.content}<select id="simulation-content" value={content} onChange={event => {setContent(event.target.value as SimulationDraft['content']); markChanged();}}>
              {(['mixed', 'posts', 'comments'] as const).map(value => <option key={value} value={value}>{copy.simulation.contentLabels[value]}</option>)}
            </select></label>
            <label>{copy.simulation.mode}<select id="simulation-mode" value={mode} onChange={event => {setMode(event.target.value as SimulationDraft['mode']); markChanged();}}>
              <option value="topic">{copy.simulation.topic}</option><option value="event">{copy.simulation.event}</option>
            </select></label>
          </div>
        </> : <>
          <label htmlFor="study-term">{copy.term}</label>
          <input id="study-term" required minLength={2} maxLength={120} value={term} onChange={event => {setTerm(event.target.value); markChanged();}} />
          <p>{copy.country} · {regionNames.of('TR')}</p>
          <div className="study-months">
            <label>{copy.from}<input type="month" required value={start} min="2000-01" max={lastCompleteMonth}
              onChange={event => {setStart(event.target.value); markChanged();}} /></label>
            <label>{copy.to}<input type="month" required value={end} min={start || '2000-01'} max={lastCompleteMonth}
              onChange={event => {setEnd(event.target.value); markChanged();}} /></label>
          </div>
        </>}
        {(csv || access === 'ready') && <label className="study-consent">
          <input type="checkbox" checked={permission} onChange={event => setPermission(event.target.checked)} />
          {csv ? copy.permission : copy.officialPermission}
        </label>}
        <div className="product-actions">
          <button className="entry-action" type="submit">{csv || simulation || access === 'ready' ? copy.run : copy.review}</button>
          {(csv || simulation) && <button className="product-secondary" type="button" onClick={() => void submit(false)}>{copy.review}</button>}
        </div>
      </fieldset>
      {saving && <p role="status">{copy.save}</p>}
      {!saving && draft?.scope && !error && <p role="status">{csv ? copy.prepared : access === 'ready' ? copy.ready : copy.saved}</p>}
      {selected === 'trends' && access && access !== 'ready' && <p className="entry-note">{workspaceMessage(copy, access)}</p>}
      {error && <p className="study-error" role="alert">{csvError ? t(csvError)
        : selected === 'trends' && Object.hasOwn(scopeErrors, error) ? scopeErrors[error as keyof typeof scopeErrors]
        : simulation && error === 'invalid_input' ? copy.simulation.invalidScope : workspaceMessage(copy, error)}</p>}
    </form>
  </section>;
}
