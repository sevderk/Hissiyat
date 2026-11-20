'use client';

import {useEffect, useRef, useState} from 'react';
import {useLocale, useTranslations} from 'next-intl';
import {projectAIInterpretation, projectEvidencePackage, type AIInterpretation, type EvidenceFact, type EvidencePackage} from '@/lib/research-interpretation';
import {evidenceLabels} from '@/lib/expression-evidence';
import {workspaceRequest} from '@/lib/research-workspace';
import styles from './topic-research.module.css';

const errorCodes = ['model_disabled', 'model_unavailable', 'model_mismatch', 'backend_unavailable', 'setup_required', 'model_timeout', 'unsupported_claim', 'invalid_model_output', 'evidence_expired', 'busy', 'invalid_input', 'invalid_evidence', 'local_address_required', 'no_matching_evidence', 'interpretation_not_supported'] as const;
type ErrorCode = typeof errorCodes[number];

async function failureCode(response: Response, fallback: ErrorCode): Promise<ErrorCode> {
  if (response.status === 403) return 'local_address_required';
  if (response.status === 404) return 'setup_required';
  const data: unknown = await response.json().catch(() => null);
  return (typeof data === 'object' && data !== null && 'code' in data && errorCodes.find(code => code === data.code)) || fallback;
}

function FactObservation({fact}: {fact: EvidenceFact}) {
  const t = useTranslations('TopicResearch.ai');
  const labels = useTranslations('TopicResearch.documentEvidence');
  const imported = useTranslations('TopicResearch.importedTrends');
  const locale = useLocale();
  const format = new Intl.NumberFormat(locale, {maximumFractionDigits: 4});
  const display = (key: string) => fact.values[key] == null ? t('unknown') : typeof fact.values[key] === 'number'
    ? format.format(fact.values[key]) : String(fact.values[key]);
  switch (fact.metric) {
    case 'polis_coverage': return <p>{t('facts.polis_coverage', {examined: display('examined'), eligible: display('eligible'),
      selected: display('selected'), respondents: display('respondents')})}</p>;
    case 'polis_votes': return <p>{t('facts.polis_votes', {statement: fact.values.statement as number, agree: display('agree'),
      disagree: display('disagree'), pass: display('pass'), responses: display('responses')})}</p>;
    case 'polis_limits': return <p>{t('facts.polis_limits')}</p>;
    case 'sample': return <p>{t('facts.sample', {retrieved: display('retrieved'), selected: display('selected'), analyzed: display('analyzed')})}</p>;
    case 'discussion_coverage': return <p>{t('facts.discussion_coverage', {posts: display('posts'), comments: display('comments'),
      analyzedPosts: display('analyzed_posts'), analyzedComments: display('analyzed_comments')})}</p>;
    case 'source_scope': return <p>{t('facts.source_scope', {limit: display('max_items'), examined: display('examined'), eligible: display('eligible')})}</p>;
    case 'coverage': return <p>{t('facts.coverage', {first: display('first'), last: display('last'), days: display('active_days')})}</p>;
    case 'expression': {
      const label = evidenceLabels.find(value => value === fact.values.label);
      return <p>{t('facts.expression', {label: label ? labels(`labels.${label}`) : t('unknown'),
        count: display('matched'), denominator: fact.denominator ?? t('unknown')})}</p>;
    }
    case 'no_expression_matches': return <p>{t('facts.no_expression_matches', {count: fact.denominator ?? t('unknown')})}</p>;
    case 'topic_partition': return <p>{t('facts.topic_partition', {method: fact.method === 'nmf' ? 'TF-IDF + NMF' : 'MiniLM + K-means',
      sizes: ['group_1', 'group_2', 'group_3'].filter(key => key in fact.values).map(display).join(' / '),
      count: fact.denominator ?? t('unknown'), assigned: display('assigned'), unassigned: display('unassigned'), silhouette: display('silhouette')})}
      {' '}{t('terms', {terms: ['terms_1', 'terms_2', 'terms_3'].map(key => fact.values[key]).filter(Boolean).join(' · ') || t('unknown')})}</p>;
    case 'agreement': return <p>{t('facts.agreement', {score: display('ari'), count: fact.denominator ?? t('unknown')})}</p>;
    case 'geography': return <p>{t('facts.geography', {geography: fact.values.geography === 'UNKNOWN' ? t('unknown') : display('geography')})}</p>;
    case 'search_summary': return <p>{t('facts.search_summary', {first: display('first_period'), last: display('last_period'),
      nonzero: display('nonzero'), zero: display('ambiguous_zero'), missing: display('missing'), suppressed: display('suppressed'),
      direction: t(`directions.${fact.values.direction as 'increased' | 'decreased' | 'unchanged' | 'insufficient'}`)})}</p>;
    case 'csv_coverage': return <p>{t('facts.csv_coverage', {count: display('observations'), observed: display('observed'),
      missing: display('missing'), suppressed: display('suppressed'), zero: display('ambiguous_zero'),
      first: display('first_period'), last: display('last_period'), interval: imported(fact.values.interval as 'daily' | 'weekly' | 'monthly' | 'yearly')})}</p>;
    case 'csv_extremes': return <p>{t('facts.csv_extremes', {peak: display('peak'), peakDate: display('peak_date'),
      peaks: display('peak_ties'), trough: display('trough'), troughDate: display('trough_date'), troughs: display('trough_ties')})}</p>;
    case 'csv_change': return <p>{t('facts.csv_change', {first: display('first'), last: display('last'), change: display('change'),
      firstDate: display('first_date'), lastDate: display('last_date')})}</p>;
    case 'csv_origin': return <p>{t('facts.csv_origin')} <code className={styles.trendsHash}>{display('sha256')}</code></p>;
    case 'csv_limits': return <p>{t('facts.csv_limits')}</p>;
    case 'historical_coverage': return <p>{t('facts.historical_coverage', {legacy: display('legacy'), updated: display('updated'),
      shared: display('shared'), oldOnly: display('legacy_only'), newOnly: display('updated_only'), long: display('long_documents')})}</p>;
    case 'historical_expressions': return <p>{t('facts.historical_expressions', {legacy: display('legacy'), oldTotal: display('legacy_denominator'),
      updated: display('updated'), newTotal: display('updated_denominator'), paired: display('paired_documents'),
      oldPaired: display('paired_legacy'), newPaired: display('paired_updated')})}</p>;
    case 'historical_clusters': return <p>{t('facts.historical_clusters', {legacy: display('legacy_ari'), updated: display('updated_ari'),
      nmf: display('updated_nmf_silhouette'), minilm: display('updated_minilm_silhouette')})}</p>;
    case 'historical_origin': return <p>{t('facts.historical_origin', {examined: display('examined'), query: display('query'), retrieved: display('retrieved_at')})}</p>;
    case 'historical_limits': return <p>{t('facts.historical_limits')}</p>;
    default: {
      const metric = fact.metric as 'temporal_comparison' | 'expression_unavailable' | 'topic_validity' | 'topics_unavailable' |
        'expression_validity' | 'analysis_unavailable' | 'search_unverified' | 'search_limits' | 'context' | 'generalization';
      return <p>{t(`facts.${metric}`)}</p>;
    }
  }
}

export function ResearchInterpretationAI({evidence: supplied, runId, caseId, id = 'ai-research-interpretation'}:
  ({evidence: EvidencePackage; runId: string; caseId?: never} | {caseId: 'polis'; evidence?: never; runId?: never}) & {id?: string}) {
  const t = useTranslations('TopicResearch.ai');
  const locale = useLocale() as 'tr' | 'en';
  const resultText = useTranslations('ResultPresentation');
  const [accepted, setReport] = useState<AIInterpretation | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ErrorCode | null>(null);
  const [prepared, setPrepared] = useState<EvidencePackage | null>(null);
  const [connection, setConnection] = useState<'checking' | 'ready' | ErrorCode>('checking');
  const [statusRequest, setStatusRequest] = useState(0);
  const evidence = supplied ?? prepared;
  const abort = useRef<AbortController | null>(null);
  const catalogue = useRef<HTMLDetailsElement | null>(null);
  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/research-interpretation/status', {cache: 'no-store', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(6000)])})
      .then(async response => {
        const {status} = await response.json();
        if (!controller.signal.aborted) setConnection(status === 'ready' ? 'ready' :
          errorCodes.find(code => code === status) ?? (location.hostname === '127.0.0.1' ? 'setup_required' : 'local_address_required'));
      }).catch(() => {if (!controller.signal.aborted) setConnection('backend_unavailable');});
    return () => controller.abort();
  }, [statusRequest]);
  useEffect(() => {
    if (!caseId) return;
    const controller = new AbortController();
    workspaceRequest<unknown>(`cases/${caseId}`, {method: 'GET', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)])})
      .then(value => {
        if (controller.signal.aborted) return;
        const candidate = projectEvidencePackage(value);
        if (candidate?.scope.source === caseId && !candidate.fictional) setPrepared(candidate);
        else setError('invalid_evidence');
      }).catch(() => {if (!controller.signal.aborted) setError('backend_unavailable');});
    return () => controller.abort();
  }, [caseId, statusRequest]);
  const anchor = (id: string) => `ai-evidence-${evidence?.package_id}-${id}`;
  const cite = (id: string) => <a href={`#${anchor(id)}`} onClick={() => { if (catalogue.current) catalogue.current.open = true; }}>{id}</a>;
  async function generate() {
    if (!evidence || pending || connection !== 'ready') return;
    setError(null); setPending(true);
    const controller = new AbortController();
    abort.current = controller;
    try {
      const endpoint = runId ? `/api/research/runs/${runId}/interpretation`
        : `/api/research/cases/${caseId}/interpretation`;
      const response = await fetch(endpoint, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({package_id: evidence.package_id, language: locale}), cache: 'no-store', redirect: 'error',
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(165000)])});
      if (!response.ok) {
        setError(await failureCode(response, 'backend_unavailable'));
      } else {
        const checked = projectAIInterpretation(await response.json(), evidence, locale);
        if (checked) setReport(checked);
        else setError('invalid_model_output');
      }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof DOMException && failure.name === 'TimeoutError' ? 'model_timeout' : 'backend_unavailable');
    }
    finally { setPending(false); }
  }
  const displayedError = error ?? (connection !== 'ready' && connection !== 'checking' ? connection : null);
  const report = accepted && evidence ? projectAIInterpretation(accepted, evidence, locale) : null;
  const clauses = report?.result.answer ?? [];
  const paragraph = clauses.map(clause => clause.text).join(' ');
  return <section id={id} className={`${styles.panel} ${styles.aiPanel}`} aria-labelledby={`${id}-heading`} aria-busy={pending} data-model-status={connection}>
    <div className="result-ai-heading">
      <h3 id={`${id}-heading`}>{t('title')}{evidence?.scope.source === 'google_trends_csv' && (' · ' + (evidence.scope.geography === 'worldwide'
        ? t('worldwide') : new Intl.DisplayNames(locale, {type: 'region'}).of(evidence.scope.geography)))}</h3>
      {evidence && <button type="button" className={styles.aiGenerate} onClick={generate} disabled={pending || connection !== 'ready' || error === 'interpretation_not_supported'}>
        {t(pending ? 'loading' : error && connection === 'ready' ? 'retryGeneration' : 'generate')}
      </button>}
    </div>
    {connection === 'checking' && !pending && <p role="status">{t('checkingModel')}</p>}
    {pending && <p role="status">{t('waiting')}</p>}
    {displayedError && !pending && <p role={displayedError === 'model_disabled' ? 'status' : 'alert'}>
      {displayedError === 'no_matching_evidence' ? resultText('noMatches') : t(`errors.${displayedError}`)}</p>}
    {!pending && (connection !== 'ready' && connection !== 'checking' && connection !== 'model_disabled' ||
      !!caseId && !evidence && !!error) && <button type="button" className="product-secondary" onClick={() => {
        setConnection('checking'); setError(null); setStatusRequest(value => value + 1);
      }}>{t('checkModelAgain')}</button>}
    {report && <div data-testid="ai-generated-result" aria-live="polite">
      <p className="result-prose result-ai-paragraph" data-testid="ai-research-paragraph" lang={locale}>{paragraph}</p>
      <p className={styles.hint}>{resultText('boundedAi')}</p>
    </div>}
    {evidence && (
      <details ref={catalogue} className={styles.evidenceDetails}>
        <summary>{t('evidence')}</summary>
        <p className={styles.hint}>{t('observations')}</p>
        {report && <ul className={styles.aiReferences}>{clauses.map((clause, index) =>
          <li key={index} lang={locale}>{clause.text} {cite(clause.evidence_id)}</li>)}</ul>}
        <ol className={styles.explorer}>{evidence.facts.map(fact => <li key={fact.id} id={anchor(fact.id)}>
          <strong>{fact.id} · {t(`kinds.${fact.kind}`)}</strong>
          <FactObservation fact={fact} />
          <p className={styles.hint}>{t('method')} · <code>{fact.method}</code></p>
        </li>)}</ol>
        {evidence.source_reference && <a href={evidence.source_reference} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{t('source')}</a>}
      </details>
    )}
  </section>;
}
