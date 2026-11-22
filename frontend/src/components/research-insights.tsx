'use client';

import {useEffect, useRef, useState} from 'react';
import {useLocale} from 'next-intl';
import {projectInsightPlan, projectInsightReport, type InsightReport, type Priority} from '@/lib/research-insights';
import type {EvidencePackage} from '@/lib/research-interpretation';
import type {TrendsExport} from '@/lib/trends-csv';
import {workspaceRequest} from '@/lib/research-workspace';
import en from '../../messages/insights-en.json';
import tr from '../../messages/insights-tr.json';

export function ResearchInsights({runId, evidence, data, allowModel = true}: {
  runId: string; evidence: EvidencePackage; data: TrendsExport; allowModel?: boolean;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = locale === 'tr' ? tr : en;
  const path = `runs/${runId}/insights/${evidence.package_id}`;
  const anchor = (id: string) => `insight-${evidence.package_id}-${id}`;
  const [raw, setRaw] = useState<unknown>(null);
  const [failed, setFailed] = useState(false);
  const [model, setModel] = useState('checking');
  const [plan, setPlan] = useState<Priority[] | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(false);
  const active = useRef<AbortController | null>(null);
  const report = raw ? projectInsightReport(raw, runId, evidence, data) : null;
  const canPlan = allowModel && Boolean(report?.candidates.length) && !(plan ?? report?.priorities);
  useEffect(() => {
    const controller = new AbortController();
    workspaceRequest<unknown>(path, {method: 'GET', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)])})
      .then(value => {if (!controller.signal.aborted) setRaw(value);})
      .catch(() => {if (!controller.signal.aborted) setFailed(true);});
    return () => {controller.abort(); active.current?.abort();};
  }, [path]);
  useEffect(() => {
    if (!canPlan) return;
    const controller = new AbortController();
    fetch('/api/research-interpretation/status', {cache: 'no-store', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(6000)])})
      .then(async response => {const value = await response.json(); if (!controller.signal.aborted) setModel(value.status);})
      .catch(() => {if (!controller.signal.aborted) setModel('unavailable');});
    return () => controller.abort();
  }, [canPlan]);

  async function generate(current: InsightReport) {
    if (active.current || model !== 'ready') return;
    const controller = new AbortController();
    active.current = controller;
    setError(false);
    setPending(true);
    try {
      const value = await workspaceRequest<unknown>(path + '/interpretation', {method: 'POST',
        data: {package_id: evidence.package_id, language: locale}, signal: AbortSignal.any([controller.signal, AbortSignal.timeout(165000)])});
      const selected = projectInsightPlan(value, runId, evidence.package_id, locale);
      if (!selected || !selected.priorities.every(id => current.candidates.some(item => item.id === id))) {
        setError(true);
        return;
      }
      if (!controller.signal.aborted) setPlan(selected.priorities);
    } catch {
      if (!controller.signal.aborted) setError(true);
    } finally {
      active.current = null;
      if (!controller.signal.aborted) setPending(false);
    }
  }

  const region = evidence.scope.geography === 'worldwide' ? copy.worldwide : new Intl.DisplayNames(locale, {type: 'region'}).of(evidence.scope.geography);
  const formatDate = (value: string) => new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeZone: 'UTC'}).format(new Date(`${value}T00:00:00Z`));
  const formatNumber = new Intl.NumberFormat(locale, {maximumFractionDigits: 2});
  const difference = new Intl.NumberFormat(locale, {maximumFractionDigits: 2, signDisplay: 'always'});
  const fill = (message: string, values: Record<string, string | number>) => message.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key]));
  const selected = allowModel ? plan ?? report?.priorities : null;

  return <section className="product-result-card study-insights" data-testid="study-insights" aria-labelledby={anchor('heading')}>
    <h3 id={anchor('heading')}>{copy.title} · {region}</h3>
    {!report && <p role={failed || raw ? 'alert' : 'status'}>{failed || raw ? copy.unavailable : copy.loading}</p>}
    {report && <>
      {!report.claims.length && <p>{copy.insufficient}</p>}
      {report.claims.map(claim => <div key={claim.id} id={anchor(claim.id)} className="study-insight-claim">
        <h4>{copy[claim.method].title}</h4>
        <p>{fill(copy[claim.method].finding, {a: difference.format(claim.changes[0]), b: difference.format(claim.changes[1] ?? 0)})}</p>
        <details className="product-disclosure">
          <summary>{copy.evidence}</summary>
          <ul>{claim.periods.map(period => <li key={period.first}>
            <time dateTime={period.first}>{formatDate(period.first)}</time>
            {period.first !== period.last && <> – <time dateTime={period.last}>{formatDate(period.last)}</time></>}
            {' · '}{fill(copy.period, {value: formatNumber.format(period.value), n: period.n})}
          </li>)}</ul>
          <p>{copy[claim.method].method}</p>
          <a className="entry-link" href="#trends-interpretation">{copy.originalEvidence}</a>
        </details>
      </div>)}
      <details className="product-disclosure"><summary>{copy.limits}</summary>
        <p>{fill(copy.coverage, report.coverage)}</p><p>{copy.measurement}</p>
      </details>
      {canPlan && <div className="product-actions" aria-busy={pending}>
        <button type="button" className="product-secondary" onClick={() => void generate(report)} disabled={model !== 'ready' || pending}>
          {pending ? copy.working : error ? copy.retry : copy.rank}
        </button>
        {model !== 'ready' && <p role="status">{model === 'checking' ? copy.checking : model === 'model_disabled' ? copy.disabled : copy.modelUnavailable}</p>}
        {error && <p role="alert">{copy.rejected}</p>}
      </div>}
      {report && selected && <section aria-labelledby={anchor('hypotheses')} data-testid="insight-priorities" className="study-hypotheses">
        <h4 id={anchor('hypotheses')}>{copy.hypotheses}</h4><p>{copy.hypothesesNote}</p>
        <ol>{selected.map(id => {
          const candidate = report.candidates.find(item => item.id === id)!;
          return <li key={id}>
            <strong>{copy.options[id].hypothesis}</strong> <a className="entry-link" href={'#' + anchor(candidate.evidence)}>{candidate.evidence}</a>
            <p>{copy.options[id].question}</p><p>{copy.options[id].test}</p>
          </li>;
        })}</ol>
      </section>}
    </>}
  </section>;
}
