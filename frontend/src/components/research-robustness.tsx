'use client';

import {useEffect, useMemo, useRef, useState} from 'react';
import {useLocale, useTranslations} from 'next-intl';
import {evidenceFor, projectRobustnessPlan, projectRobustnessReport, type RobustnessReport} from '@/lib/research-robustness';
import type {EvidencePackage} from '@/lib/research-interpretation';
import type {TrendsExport} from '@/lib/trends-csv';
import {workspaceRequest} from '@/lib/research-workspace';
import en from '../../messages/robustness-en.json';
import tr from '../../messages/robustness-tr.json';

const comparisons = [3, 7, 14].flatMap(width => [0, 1].map(offset => ({width, offset})));
const message = (template: string, values: Record<string, number | string>) =>
  template.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key]));

export function ResearchRobustness({runId, evidence, data, allowModel = true}: {
  runId: string; evidence: EvidencePackage; data: TrendsExport; allowModel?: boolean;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const r = useTranslations('ResultPresentation');
  const copy = locale === 'tr' ? tr : en;
  const path = `runs/${runId}/insights/${evidence.package_id}/robustness`;
  const anchor = (part: string) => `robustness-${evidence.package_id}-${part}`;
  const [report, setReport] = useState<RobustnessReport | null>(null);
  const [failed, setFailed] = useState(false);
  const [model, setModel] = useState<'unready' | 'ready' | 'model_disabled' | 'model_unavailable'>('unready');
  const [plan, setPlan] = useState<RobustnessReport['plan']>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(false);
  const operation = useRef<AbortController | null>(null);
  const dates = useMemo(() => new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeZone: 'UTC'}), [locale]);
  const format = new Intl.NumberFormat(locale, {maximumFractionDigits: 2});
  const signed = new Intl.NumberFormat(locale, {maximumFractionDigits: 2, signDisplay: 'exceptZero'});
  const scope = evidence.scope.geography;
  const region = scope === 'worldwide' ? copy.worldwide : new Intl.DisplayNames(locale, {type: 'region'}).of(scope) ?? scope;
  const selected = allowModel ? plan ?? report?.plan : null;
  const canTry = allowModel && report && report.status !== 'insufficient' && report.allowed.length >= 2 && !selected;

  useEffect(() => {
    const controller = new AbortController();
    workspaceRequest<unknown>(path, {method: 'GET', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)])})
      .then(value => {
        if (controller.signal.aborted) return;
        const verified = projectRobustnessReport(value, runId, evidence, data);
        if (verified) setReport(verified);
        else setFailed(true);
      })
      .catch(() => {if (!controller.signal.aborted) setFailed(true);});
    return () => {controller.abort(); operation.current?.abort();};
  }, [path, runId, evidence, data]);

  useEffect(() => {
    if (!canTry) return;
    const controller = new AbortController();
    fetch('/api/research-interpretation/status', {cache: 'no-store', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(6000)])})
      .then(async response => {
        const value = await response.json();
        if (!controller.signal.aborted) setModel(value.status === 'ready' || value.status === 'model_disabled' ? value.status : 'model_unavailable');
      })
      .catch(() => {if (!controller.signal.aborted) setModel('model_unavailable');});
    return () => controller.abort();
  }, [canTry]);

  async function ask(allowed: RobustnessReport['allowed']) {
    if (operation.current || model !== 'ready') return;
    const controller = new AbortController();
    operation.current = controller;
    setPending(true);
    setError(false);
    try {
      const value = await workspaceRequest<unknown>(path + '/interpretation', {method: 'POST',
        data: {package_id: evidence.package_id, language: locale},
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(165000)])});
      const checked = projectRobustnessPlan(value, runId, evidence.package_id, allowed);
      if (!controller.signal.aborted) {
        if (checked) setPlan(checked.plan);
        else setError(true);
      }
    } catch {
      if (!controller.signal.aborted) setError(true);
    } finally {
      operation.current = null;
      if (!controller.signal.aborted) setPending(false);
    }
  }

  const followUp = (test: keyof typeof copy.tests) => <div className="study-insight-claim">
    <p><strong>{copy.tests[test].why}</strong></p>
    <p>{copy.tests[test].how}</p>
    <ul>{evidenceFor(test).map(part => <li key={part}><a className="entry-link" href={'#' + anchor(part)}
      onClick={() => {
        const target = document.getElementById(anchor(part));
        const disclosure = target instanceof HTMLDetailsElement ? target : target?.querySelector('details');
        if (disclosure) disclosure.open = true;
      }}>{copy[part]}</a></li>)}</ul>
  </div>;

  return <section className="product-result-card study-insights" data-testid="research-robustness" aria-labelledby={anchor('heading')}>
    <h3 id={anchor('heading')}>{copy.title} · {region}</h3>
    {!report && <p role={failed ? 'alert' : 'status'}>{failed ? copy.unavailable : copy.loading}</p>}
    {report && <>
      <p data-testid="robustness-status"><strong>{copy[report.status]}</strong></p>
      <details className="product-disclosure" data-testid="robustness-method">
      <summary>{r('trendSensitivity')}</summary>
      <p>{message(copy.duration, {first: dates.format(new Date(report.first)), last: dates.format(new Date(report.last)), ...report.coverage})}</p>
      <div id={anchor('windows')}>
        {report.windows.length > 0 && <>
          <p>{message(copy.range, {valid: report.windows.length, min: signed.format(Math.min(...report.windows.map(item => item.delta))),
            max: signed.format(Math.max(...report.windows.map(item => item.delta)))})}</p>
          <details className="product-disclosure">
            <summary>{copy.windows}</summary>
            <p>{copy.windowMethod}</p>
            <div className="study-robustness-table">
              <table aria-label={copy.windows}>
                <thead><tr><th scope="col">{copy.width}</th><th scope="col">{copy.offset}</th><th scope="col">{copy.change}</th></tr></thead>
                <tbody>{comparisons.map(({width, offset}) => {
                  const window = report.windows.find(item => item.width === width && item.offset === offset);
                  return <tr key={`${width}-${offset}`}><td>{width}</td><td>{offset}</td><td>{window ? signed.format(window.delta) : copy.unusable}</td></tr>;
                })}</tbody>
              </table>
            </div>
          </details>
        </>}
      </div>
      {report.halves && <details id={anchor('halves')} className="product-disclosure">
        <summary>{copy.halves}</summary>
        <p>{message(copy.halfResult, {mean: signed.format(report.halves.mean_delta), median: signed.format(report.halves.median_delta),
          trimmed: signed.format(report.halves.without_max_delta)})}</p>
        <p>{message(copy.halfMethod, {early: report.halves.used[0], late: report.halves.used[1], slots: report.halves.slots})}</p>
      </details>}
      {report.movement && report.movement.median_step !== null && <details id={anchor('movement')} className="product-disclosure">
        <summary>{copy.movement}</summary>
        <p>{message(copy.movementResult, {median: format.format(report.movement.median_step), large: report.movement.large_steps,
          pairs: report.movement.pairs, triples: report.movement.triples, reversals: report.movement.reversals, peaks: report.movement.peaks})}</p>
        <p>{copy.movementMethod}</p>
      </details>}
      <details id={anchor('coverage')} className="product-disclosure">
        <summary>{copy.coverage}</summary>
        <p>{message(copy.coverageResult, report.coverage)}</p><p>{copy.limits}</p>
      </details>
      {report.baseline && <section className="study-hypotheses" aria-labelledby={anchor('follow')}>
        <h4 id={anchor('follow')}>{copy.follow}</h4>
        {followUp(report.baseline)}
      </section>}
      </details>
      {(canTry || selected) && <details className="product-disclosure result-ai">
      <summary>{r('optionalAI')}</summary>
      {canTry && <div className="product-actions" aria-busy={pending}>
        <button type="button" className="product-secondary" onClick={() => void ask(report.allowed)} disabled={model !== 'ready' || pending}>
          {pending ? copy.busy : copy.ai}
        </button>
        {model !== 'ready' && <p role="status">{copy[model]}</p>}
        {error && <p role="alert">{copy.failure}</p>}
      </div>}
      {selected && <section className="study-hypotheses" aria-labelledby={anchor('experimental')} data-testid="robustness-plan">
        <h4 id={anchor('experimental')}>{copy.experimental}</h4>
        {selected.test === report.baseline ? <p>{copy.same}</p> : followUp(selected.test)}
        <p>{copy.not_tested}</p>
      </section>}
      </details>}
    </>}
  </section>;
}
