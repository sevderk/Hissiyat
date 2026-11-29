'use client';

import {useEffect, useState} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {ResearchResultLayout} from './research-result-layout';
import {researchCopy} from '@/lib/research-copy';
import {TrendsStudyResultView} from './trends-study-result';
import {TrendsRelatedResult} from './trends-related-result';
import {trendsStudyCopy} from '@/lib/trends-study-copy';
import {TrendsCsvResults} from './trends-csv-results';
import {DiscussionResearchResult} from './topic-research';
import {ResearchInterpretationAI} from './research-interpretation';
import {projectResearchResult} from '@/lib/topic-research';
import {projectEvidencePackage, type EvidencePackage} from '@/lib/research-interpretation';
import {workspaceMessage, workspaceRequest, type Draft, type ExploreDraft, type Run, type RunItem, type WorkspaceCopy} from '@/lib/research-workspace';
import {TextStudyResult} from './text-study';
import {textCopy} from '@/lib/text-study';
import {wikiCopy} from '@/lib/wiki-pageviews';
import {WikiComparisonResult, WikiPageviewsResult} from './wiki-pageviews';
import {CrossStudyResult} from './cross-study';
import {crossCopy} from '@/lib/cross-study';
import {LiveTrendsResultView, WikiTrendsResultView} from './trends-live';
import {liveTrendsCopy} from '@/lib/trends-live';
import {LiveDiscourseResultView} from './live-discourse';
import {liveDiscourseCopy} from '@/lib/live-discourse';

const historyCopy = {
  tr: {saved: 'Kalıcı olarak kaydedildi', temporary: 'Geçici sonuç', save: 'Yerel geçmişe kaydet',
    consent: 'Soruyu, kaynak bilgilerini ve bu sonucu en fazla 30 gün bu bilgisayarda sakla.'},
  en: {saved: 'Saved to local history', temporary: 'Temporary result', save: 'Save to local history',
    consent: 'Keep the question, source details and this result on this computer for up to 30 days.'},
};

function formatDate(value: string, locale: string, dateStyle: 'short' | 'medium' = 'medium') {
  return new Intl.DateTimeFormat(locale, {dateStyle, timeZone: 'UTC'}).format(new Date(value));
}

function formatTimestamp(value: string, locale: string) {
  return new Intl.DateTimeFormat(locale, {dateStyle: 'short', timeStyle: 'short'}).format(new Date(value));
}

export function ResearchRunList({copy, savedPilot = false}: {copy: WorkspaceCopy; savedPilot?: boolean}) {
  const locale = useLocale();
  const language = locale === 'tr' ? 'tr' : 'en';
  const pilot = researchCopy[locale === 'tr' ? 'tr' : 'en'].p1;
  const [items, setItems] = useState<RunItem[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    workspaceRequest<{runs: RunItem[]; history_error?: string}>('runs', {method: 'GET', signal: controller.signal}).then(data => {
      if (!controller.signal.aborted) {setItems(data.runs); setHistoryError(data.history_error ?? null);}
    }).catch(error => {if (!controller.signal.aborted) setProblem(error.message);});
    return () => controller.abort();
  }, []);
  return <>
    <header className="entry-title"><h1>{copy.listTitle}</h1><p>{copy.listBody}</p></header>
    <Link className="entry-action" href="/research">{copy.start}</Link>
    {historyError && <p role="alert" className="study-error">{workspaceMessage(copy, historyError)}</p>}
    {savedPilot && <aside className="product-result-card entry-pilot-callout">
      <h2>{pilot.archiveTitle}</h2><p>{pilot.archiveBody}</p>
      <Link className="entry-link" href="/research/civil-pilot">{pilot.archiveAction}</Link>
    </aside>}
    {problem ? <p className="study-error" role="alert">{workspaceMessage(copy, problem)}</p>
      : !items ? <p role="status">{copy.opening}</p>
      : !items.length ? <p className="entry-note">{copy.empty}</p>
      : <ul className="entry-source-list study-history">{items.map(item => <li className="entry-source" key={item.id}>
        <div className="entry-source-copy">
          <p className="entry-meta">{item.source === 'wiki_pageviews' ? wikiCopy[locale === 'tr' ? 'tr' : 'en'].source
            : item.source === 'wiki_explore' ? crossCopy[language].title
            : item.source === 'wiki_trends' ? liveTrendsCopy[language].wikiCross.badge
            : item.source === 'discourse' ? liveDiscourseCopy[language].badge
            : item.source === 'text' ? textCopy[locale === 'tr' ? 'tr' : 'en'].title : item.source === 'explore' ? 'Explore CSV'
            : item.source === 'trends_simulation' || item.fictional ? trendsStudyCopy[locale === 'tr' ? 'tr' : 'en'].fiction
            : item.source === 'simulation' ? copy.simulation.title : copy.apiLabel} · {copy.states[item.status]}</p>
          <h2><Link className="entry-link" href={'/results/' + item.id}>{item.source === 'text'
            ? textCopy[locale === 'tr' ? 'tr' : 'en'].questions[item.term === 'topics' ? 'topics' : 'terms'] : item.term}</Link></h2>
          <p>{formatTimestamp(item.created_at, locale)} · {item.saved_at ? historyCopy[language].saved : historyCopy[language].temporary}</p>
        </div>
      </li>)}</ul>}
  </>;
}

function ApiResult({run, copy, evidence}: {run: Run; copy: WorkspaceCopy; evidence: EvidencePackage[]}) {
  const locale = useLocale();
  if (run.result?.kind !== 'trends') return null;
  const {data, profile} = run.result;
  const summary = data.summary;
  if (!summary) return <p role="alert" className="study-error">{copy.errors.invalid_response}</p>;
  const fictional = data.source === 'fictional_trends_research';
  const sourced = evidence.find(item => item.scope.source === 'google_trends' && item.scope.query === data.term &&
    item.scope.start_date === data.start_month && item.scope.end_date === data.end_month &&
    item.scope.geography === summary.geography && item.scope.requested_geography === data.requested_geography &&
    item.source_reference === 'https://trends.googleapis.com' && item.fictional === fictional);
  const fact = sourced?.facts.find(item => item.metric === 'search_summary' && item.kind === 'observed');
  if ((!fictional && data.source !== 'google_trends_research') || data.measurement !== 'consistently_scaled_search_interest' ||
      run.scope.source !== 'trends' || run.scope.term !== data.term || run.scope.start !== data.start_month ||
      run.scope.end !== data.end_month || run.scope.geography !== summary.geography || !fact ||
      !Object.entries(fact.values).every(([key, value]) => summary[key as keyof typeof summary] === value)) {
    return <p role="alert" className="study-error">{copy.errors.invalid_response}</p>;
  }
  const labels = {
    tr: {daily: 'Günlük', weekly: 'Haftalık', monthly: 'Aylık', yearly: 'Yıllık'},
    en: {daily: 'Daily', weekly: 'Weekly', monthly: 'Monthly', yearly: 'Yearly'},
  };
  const cadence = labels[locale === 'tr' ? 'tr' : 'en'][summary.cadence];
  const studyCopy = trendsStudyCopy[locale === 'tr' ? 'tr' : 'en'];
  const region = new Intl.DisplayNames(locale, {type: 'region'}).of(summary.geography);
  const direction = {increased: copy.up, decreased: copy.down, unchanged: copy.same, insufficient: copy.insufficient};
  const availability = copy.availability.replace('{observed}', String(summary.nonzero)).replace('{zeros}', String(summary.ambiguous_zero))
    .replace('{missing}', String(summary.missing)).replace('{suppressed}', String(summary.suppressed));
  return <ResearchResultLayout lead={{id: 'official-trends-result', question: copy.question.replace('{term}', () => data.term),
    answer: direction[summary.direction], badge: fictional ? studyCopy.fiction + ' · ' + copy.fixtureLabel : copy.apiLabel,
    scope: `${copy.scope} · ${region} · ${data.start_month} – ${data.end_month}`}}
    caution={<p>{copy.limits}</p>}
    next={<Link className="entry-link" href="/research?question=interest&mode=top_queries#trends-workbench">{studyCopy.modes.top_queries}</Link>}
    details={<><p>{copy.measurement}</p><p>{availability}</p><p>{profile} · {fact.id}</p>
      {!fictional && <a className="entry-link" href="https://developers.google.com/search/apis/trends">{studyCopy.official}</a>}
    </>}>
    {fictional && <p className="entry-note">{copy.fixtureHelp}</p>}
    <section className="product-result-card study-panel">
      <h2>{fictional ? studyCopy.fixturePeriods : copy.observed}</h2>
      <p>{formatDate(summary.first_period, locale)} – {formatDate(summary.last_period, locale)} · {cadence}</p>
      {summary.peak_period && <p>{copy.peak.replace('{date}', formatDate(summary.peak_period, locale))}</p>}
    </section>
  </ResearchResultLayout>;
}

export function ResearchRunPage({runId, copy}: {runId: string; copy: WorkspaceCopy}) {
  const locale = useLocale();
  const history = historyCopy[locale === 'tr' ? 'tr' : 'en'];
  const router = useRouter();
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [pending, setPending] = useState(false);
  const [permission, setPermission] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function check() {
      try {
        const value = await workspaceRequest<Run>('runs/' + runId, {method: 'GET', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)])});
        if (controller.signal.aborted) return;
        setRun(value);
        if (value.status === 'running') timer = setTimeout(check, 400);
      } catch (failure) {
        if (controller.signal.aborted) return;
        const code = failure instanceof Error ? failure.message : 'backend_unavailable';
        if (code === 'not_found') setRun(null);
        setError(code);
      }
    }
    void check();
    return () => {clearTimeout(timer); controller.abort();};
  }, [runId, reload]);

  const expiresAt = run?.expires_at;
  useEffect(() => {
    if (!expiresAt) return;
    let timer: ReturnType<typeof setTimeout>;
    const expiry = Date.parse(expiresAt);
    function schedule() {
      const remaining = expiry - Date.now();
      if (remaining > 0) {
        // Browsers use a signed 32-bit timeout. A 30-day record must not
        // expire immediately when its delay exceeds that range.
        timer = setTimeout(schedule, Math.min(remaining, 2_147_483_647));
      } else {
        setRun(null);
        setError('not_found');
      }
    }
    schedule();
    return () => clearTimeout(timer);
  }, [expiresAt]);

  async function action(name: 'cancel' | 'delete' | 'copy' | 'save') {
    if (!run || pending) return;
    if (name === 'delete' && !window.confirm(copy.removeConfirm)) return;
    setPending(true); setError(null);
    try {
      if (name === 'cancel') {
        await workspaceRequest('runs/' + runId + '/cancel', {method: 'POST'});
        setReload(value => value + 1);
      } else if (name === 'delete') {
        await workspaceRequest('runs/' + runId, {method: 'DELETE'});
        router.push('/results');
      } else if (name === 'save') {
        setRun(await workspaceRequest<Run>('runs/' + runId + '/save', {method: 'POST', data: {permission}}));
      } else {
        const draft = await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: run.source}});
        const explore = (value: ExploreDraft) => value.reference_kind === 'relative' || value.reference_kind === 'csv_only'
          ? value : {source: 'explore', url: value.url, sha256: value.sha256, question: value.question,
              geography_source: value.geography_source, reference_kind: value.reference_kind};
        const scope = run.scope.source === 'explore' ? explore(run.scope)
          : run.scope.source === 'wiki_explore' ? {...run.scope, explore: explore(run.scope.explore)} : run.scope;
        await workspaceRequest('drafts/' + draft.id, {method: 'PATCH', data: {scope, version: draft.version}});
        router.push('/research/' + draft.id);
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'backend_unavailable');
      if (name === 'cancel') setReload(value => value + 1);
    } finally {setPending(false);}
  }

  const evidence = (run?.evidence ?? []).map(projectEvidencePackage).filter((item): item is EvidencePackage => Boolean(item));
  const saveable = run?.status === 'completed' && !run.fictional && ['wiki_explore', 'explore', 'wiki_pageviews', 'trends', 'wiki_trends', 'discourse'].includes(run.source);
  const simulation = run?.result?.kind === 'simulation' && run.scope.source === 'simulation' ? projectResearchResult(run.result.data) : null;
  const localSimulation = simulation?.scope.source === 'lemmy_fixture' && run?.scope.source === 'simulation'
    && simulation.scope.query === run.scope.term && simulation.scope.content === run.scope.content && simulation.scope.mode === run.scope.mode ? simulation : null;
  const simulationEvidence = localSimulation && evidence.find(item => item.fictional && item.scope.source === 'lemmy_fixture'
    && item.scope.query === localSimulation.scope.query && item.scope.content === localSimulation.scope.content
    && item.scope.mode === localSimulation.scope.mode && item.scope.geography === 'UNKNOWN'
    && item.scope.start_date === localSimulation.scope.start_date && item.scope.end_date === localSimulation.scope.end_date
    && item.facts.find(fact => fact.metric === 'sample')?.values.selected === localSimulation.records.length);
  return <>
    <Link className="entry-link entry-back" href="/results">← {copy.backResults}</Link>
    <header className="entry-title result-page-title">{run?.result?.kind !== 'wiki_explore' && run?.result?.kind !== 'wiki_trends' && run?.result?.kind !== 'discourse' && <h1>{copy.requestTitle}</h1>}
      {run && <p>{copy.expires.replace('{date}', formatTimestamp(run.expires_at, locale))}</p>}
    </header>
    {error && <p className="study-error" role="alert">{workspaceMessage(copy, error)}</p>}
    {run?.history_error && <p className="study-error" role="alert">{workspaceMessage(copy, run.history_error)}</p>}
    {!run && !error && <p role="status">{copy.opening}</p>}
    {run?.status === 'running' && <p role="status">{copy.progress}</p>}
    {run?.status === 'failed' && <p className="study-error" role="alert">{workspaceMessage(copy, run.code ?? 'invalid_response')}</p>}
    {run?.status === 'cancelled' && <p role="status">{copy.cancelled}</p>}
    {run?.result && <div className="study-run-content">
      {run.result.kind === 'explore' && run.scope.source === 'explore' &&
        <TrendsCsvResults data={{...run.result.data, source: 'google_trends_website_csv', measurement: 'request_relative_0_to_100'}}
          sha256={run.scope.sha256} runId={run.id} evidence={evidence} analysis={run.analysis}
          question={run.scope.question} geographySource={run.scope.geography_source} referenceKind={run.scope.reference_kind} />}
      {run.result.kind === 'trends' && run.scope.source === 'trends' && ('series' in run.result.data
        ? <LiveTrendsResultView key={run.id} runId={run.id} scope={run.scope} data={run.result.data} analysis={run.analysis} />
        : <ApiResult run={run} copy={copy} evidence={evidence} />)}
      {run.result.kind === 'trends_related' && run.scope.source === 'trends_related' &&
        <TrendsRelatedResult result={run.result.data} scope={run.scope} copy={copy} />}
      {run.result.kind === 'text' && run.scope.source === 'text' && <TextStudyResult scope={run.scope} result={run.result.data} />}
      {run.result.kind === 'wiki_pageviews' && run.scope.source === 'wiki_pageviews' &&
        <WikiPageviewsResult key={run.id} scope={run.scope} data={run.result.data}
          analysis={run.analysis} runId={run.id} saved={run.series_interpretation} />}
      {run.result.kind === 'wiki_comparison' && run.scope.source === 'wiki_pageviews' && run.analysis &&
        <WikiComparisonResult key={run.id} scope={run.scope} data={run.result.data}
          analysis={run.analysis} runId={run.id} saved={run.series_interpretation} />}
      {run.result.kind === 'wiki_explore' && run.scope.source === 'wiki_explore' &&
        <CrossStudyResult key={run.id} runId={run.id} scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'wiki_trends' && run.scope.source === 'wiki_trends' &&
        <WikiTrendsResultView key={run.id} runId={run.id} scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'discourse' && run.scope.source === 'discourse' &&
        <LiveDiscourseResultView key={run.id} runId={run.id} scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'trends_simulation' && run.scope.source === 'trends_simulation' &&
        <TrendsStudyResultView scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'simulation' && (localSimulation && simulationEvidence
        ? <div id="workspace-results"><DiscussionResearchResult result={localSimulation} interpretation={simulationEvidence.status === 'exploratory' &&
            <ResearchInterpretationAI evidence={simulationEvidence} runId={run.id} />} /></div>
        : <p className="study-error" role="alert">{workspaceMessage(copy, 'invalid_response')}</p>)}
    </div>}
    {saveable && <section className="product-result-card study-panel" aria-label={history.save}>
      <p role="status">{run?.saved_at ? history.saved : history.temporary}</p>
      {!run?.saved_at && <>
        <label className="study-consent"><input type="checkbox" checked={permission} onChange={event => setPermission(event.target.checked)} />{history.consent}</label>
        <button type="button" className="entry-action" disabled={!permission || pending} onClick={() => void action('save')}>{history.save}</button>
      </>}
    </section>}
    <div className="product-actions">
      {run?.status === 'running' ? <button type="button" className="product-secondary" disabled={pending} onClick={() => void action('cancel')}>{copy.cancel}</button>
        : run && <>
          <button type="button" className="entry-action" disabled={pending} onClick={() => void action('copy')}>{copy.copy}</button>
          <button type="button" className="product-secondary" disabled={pending} onClick={() => void action('delete')}>{copy.remove}</button>
        </>}
      {error && <button type="button" className="product-secondary" onClick={() => {setError(null); setReload(value => value + 1);}}>{copy.retry}</button>}
    </div>
  </>;
}
