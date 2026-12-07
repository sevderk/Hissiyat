'use client';

import {useEffect, useRef, useState} from 'react';
import {useLocale} from 'next-intl';
import {
  eventAnalystCopy, formatPeakLagText, mergeAnomaliesByDate,
  type EvidenceCard, type EventAnalystResponse,
} from '@/lib/event-analyst';
import type {PeakLag, SeriesAnomaly, SeriesDivergence} from '@/lib/series-analysis';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError} from '@/lib/research-workspace';
import {useRegisterEventAnalysis} from './export-toolbar';

function fill(template: string, values: Record<string, string>) {
  return template.replace(/\{([a-zA-Z]+)\}/g, (match, key: string) => values[key] ?? match);
}

type Props = {
  runId: string;
  activeDate: string;
  onSelectDate?: (isoDate: string) => void;
  anomalies?: SeriesAnomaly[];
  divergences?: SeriesDivergence[];
  peakLag?: PeakLag | null;
  triggerDate?: {date: string; seriesLabel?: string; nonce: number} | null;
};

type PendingRequest =
  | {mode: 'date'; date: string; seriesLabel?: string; scroll?: boolean; id: number}
  | {mode: 'brief'; id: number};

export function EventAnalystPanel({
  runId, activeDate, onSelectDate, anomalies = [], divergences = [], peakLag = null, triggerDate = null,
}: Props) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = eventAnalystCopy[locale];
  const registerEventAnalysis = useRegisterEventAnalysis();
  const [result, setResult] = useState<EventAnalystResponse | null>(null);
  const [pending, setPending] = useState<PendingRequest | null>(null);
  const [seenTriggerNonce, setSeenTriggerNonce] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [geminiCap, setGeminiCap] = useState<{configured: boolean; model: string} | null>(null);
  const panelRef = useRef<HTMLElement | null>(null);
  const requestSeq = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    workspaceRequest<{gemini_api_configured?: boolean; gemini_model?: string}>('capabilities', {
      method: 'GET',
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
    })
      .then(data => {
        if (!controller.signal.aborted) {
          setGeminiCap({
            configured: data.gemini_api_configured === true,
            model: typeof data.gemini_model === 'string' && data.gemini_model ? data.gemini_model : 'gemini-2.5-flash',
          });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setGeminiCap(null);
      });
    return () => controller.abort();
  }, []);

  if (triggerDate && triggerDate.nonce !== seenTriggerNonce) {
    setSeenTriggerNonce(triggerDate.nonce);
    setError(null);
    setPending({
      mode: 'date',
      date: triggerDate.date,
      seriesLabel: triggerDate.seriesLabel,
      scroll: true,
      id: triggerDate.nonce,
    });
  }

  const busyMode = pending?.mode ?? null;

  const dateFmt = new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeZone: 'UTC'});
  const shortDateFmt = new Intl.DateTimeFormat(locale, {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const numFmt = new Intl.NumberFormat(locale, {maximumFractionDigits: 2});
  const fmtDate = (iso: string) => dateFmt.format(new Date(iso.slice(0, 10) + 'T00:00:00Z'));
  const fmtShort = (iso: string) => shortDateFmt.format(new Date(iso.slice(0, 10) + 'T00:00:00Z'));

  useEffect(() => {
    if (!pending) return;
    if (pending.mode === 'date' && pending.scroll) {
      panelRef.current?.scrollIntoView({behavior: 'smooth', block: 'nearest'});
    }
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(55000)]);
    const path = pending.mode === 'date' ? `runs/${runId}/explain-date` : `runs/${runId}/ai-brief`;
    const body = pending.mode === 'date'
      ? {
        date: pending.date.slice(0, 10),
        language: locale,
        ...(pending.seriesLabel ? {series_label: pending.seriesLabel} : {}),
      }
      : {language: locale};

    workspaceRequest<EventAnalystResponse>(path, {method: 'POST', data: body, signal})
      .then(data => {
        if (!controller.signal.aborted) {
          setResult(data);
          registerEventAnalysis?.(data);
          setPending(null);
        }
      })
      .catch(failure => {
        if (!controller.signal.aborted) {
          setError(failure instanceof WorkspaceError ? failure.message : 'backend_unavailable');
          setPending(null);
        }
      });

    return () => controller.abort();
  }, [pending, runId, locale, registerEventAnalysis]);

  function startDateInvestigation(targetDate: string, seriesLabel?: string) {
    requestSeq.current += 1;
    setError(null);
    setPending({mode: 'date', date: targetDate, seriesLabel, id: requestSeq.current});
  }

  function startBrief() {
    requestSeq.current += 1;
    setError(null);
    setPending({mode: 'brief', id: requestSeq.current});
  }

  const normalizedActive = activeDate.slice(0, 10);
  const shownAnomalies = result?.anomalies?.length ? result.anomalies : anomalies;
  const mergedAnomalies = mergeAnomaliesByDate(shownAnomalies, 6);
  const shownDivergences = result?.divergences?.length ? result.divergences : divergences;
  const shownLag = result?.peak_lag !== undefined ? result.peak_lag : peakLag;

  const lagText = shownLag ? formatPeakLagText(shownLag, locale) : null;

  const renderSourcePill = (source: EvidenceCard) => (
    <a key={source.id + source.url} className="source-pill" href={source.url} target="_blank" rel="noopener noreferrer">
      <span className="source-pill-id">{source.id}</span>
      <span className="source-pill-pub">{source.publisher}</span>
      <span className="source-pill-date">{fmtShort(source.published_date)}</span>
      <span className="source-pill-title">{source.title}</span>
      <span aria-hidden="true">↗</span>
    </a>
  );

  return (
    <section ref={panelRef} className="product-result-card event-analyst" aria-labelledby="event-analyst-heading"
      data-testid="event-analyst-panel">
      <header className="event-analyst-header">
        <div>
          <h3 id="event-analyst-heading">{copy.title}</h3>
          <p className="event-analyst-subtitle">{copy.subtitle}</p>
        </div>
        {result?.model ? (
          <span className="event-analyst-model-badge">
            {result.model}{result.cached ? ` · ${copy.cachedBadge}` : ''}
          </span>
        ) : geminiCap ? (
          <span
            className={`event-analyst-model-badge ${geminiCap.configured ? '' : 'is-missing'}`}
            data-testid="gemini-capability-badge"
          >
            {geminiCap.configured
              ? fill(copy.capabilityReady, {model: geminiCap.model})
              : copy.capabilityMissing}
          </span>
        ) : null}
      </header>

      <div className="event-analyst-signals">
        <p className="event-analyst-section-label">{copy.detectedAnomalies}</p>
        {mergedAnomalies.length > 0 ? (
          <div className="anomaly-chips" role="group" aria-label={copy.detectedAnomalies}>
            {mergedAnomalies.map(group => {
              const iso = group.date;
              const isSelected = iso === normalizedActive;
              return (
                <button
                  key={`${iso}-${group.kind}`}
                  type="button"
                  className={`anomaly-chip ${group.kind === 'drop' ? 'is-drop' : 'is-spike'} ${group.is_convergent ? 'is-convergent' : ''} ${isSelected ? 'is-active' : ''}`}
                  disabled={busyMode !== null}
                  onClick={() => {
                    onSelectDate?.(iso);
                    startDateInvestigation(iso, group.primary_series_label);
                  }}
                >
                  <span className="anomaly-chip-kind">
                    {group.is_sustained_plateau ? (locale === 'tr' ? 'Plato' : 'Plateau') : copy.anomalyKinds[group.kind]}
                  </span>
                  <strong>{fmtShort(iso)}</strong>
                  {group.entries.map((entry, idx) => (
                    <span
                      key={`${iso}-${entry.series_label || idx}`}
                      className="anomaly-chip-metric"
                    >
                      <span aria-hidden="true">·</span>
                      {entry.short_label && <span className="anomaly-chip-series">{entry.short_label}</span>}
                      {entry.ratio != null && <span className="anomaly-chip-ratio">{numFmt.format(entry.ratio)}×</span>}
                    </span>
                  ))}
                </button>
              );
            })}
          </div>
        ) : (
          <p className="result-chart-note">{copy.noAnomalies}</p>
        )}

        {(lagText || shownDivergences.length > 0) && (
          <div className="divergence-strip" data-testid="divergence-lag-strip">
            <p className="event-analyst-section-label">{copy.divergenceTitle}</p>
            {lagText && <p className="lag-callout">{lagText}</p>}
            {shownDivergences.length > 0 && (
              <div className="anomaly-chips">
                {shownDivergences.slice(0, 3).map(div => (
                  <button
                    key={`div-${div.date}-${div.leader}`}
                    type="button"
                    className="anomaly-chip is-divergence"
                    disabled={busyMode !== null}
                    onClick={() => {
                      onSelectDate?.(div.date.slice(0, 10));
                      startDateInvestigation(div.date.slice(0, 10), div.leader);
                    }}
                  >
                    {fill(copy.divergenceChip, {date: fmtShort(div.date), leader: div.leader})}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="event-analyst-actions">
        <button
          type="button"
          className="entry-action"
          data-testid="investigate-date-btn"
          disabled={busyMode !== null}
          onClick={() => startDateInvestigation(normalizedActive)}
        >
          {copy.investigateDate} · {fmtDate(normalizedActive)}
        </button>
        <button
          type="button"
          className="product-secondary"
          data-testid="ai-brief-btn"
          disabled={busyMode !== null}
          onClick={() => startBrief()}
        >
          {copy.fullBrief}
        </button>
      </div>

      {busyMode && (
        <p className="event-analyst-status" role="status">
          <span className="event-analyst-pulse" aria-hidden="true" />
          <span>{busyMode === 'date' ? copy.loadingDate : copy.loadingBrief}</span>
        </p>
      )}

      {error && (
        <p className="study-error" role="alert">
          {workspaceMessage(workspaceCopy[locale], error)}
        </p>
      )}

      {result && !busyMode && (
        <div className="event-analyst-output" data-testid="event-analyst-output">
          <div className="verification-gate-badge" data-testid="verification-gate-badge">
            <strong>{copy.gateTitle}</strong>
            <span>
              {fill(copy.gateStats, {
                scanned: String(result.verification_stats.sources_scanned),
                verified: String(result.verification_stats.claims_verified),
              })}
            </span>
            {result.timing_ms && (
              <span
                className="gate-timing"
                data-testid="gate-timing-pill"
                title={fill(copy.timingTooltip, {
                  retrieval: String(result.timing_ms.retrieval_ms),
                  llm: String(result.timing_ms.llm_ms),
                  verify: String(result.timing_ms.verification_ms),
                })}
              >
                {new Intl.NumberFormat(locale, {minimumFractionDigits: 1, maximumFractionDigits: 1}).format(result.timing_ms.total_ms / 1000)}
                {locale === 'tr' ? ` ${copy.timingUnit}` : copy.timingUnit}
                {(result.model_used ?? result.model) ? ` · ${result.model_used ?? result.model}` : ''}
              </span>
            )}
            {result.verification_stats.claims_dropped > 0 && (
              <span className="gate-warning">
                {fill(copy.gateDropped, {dropped: String(result.verification_stats.claims_dropped)})}
              </span>
            )}
            {result.verification_stats.fabricated_urls_blocked > 0 && (
              <span className="gate-warning">
                {fill(copy.gateBlockedUrls, {blocked: String(result.verification_stats.fabricated_urls_blocked)})}
              </span>
            )}
            {result.window_start && result.window_end && (
              <span className="gate-window">
                {fill(copy.windowLabel, {start: fmtShort(result.window_start), end: fmtShort(result.window_end)})}
              </span>
            )}
          </div>

          {result.ai_status === 'key_missing' && (
            <aside className="entry-note event-analyst-key-notice" role="status" data-testid="gemini-key-missing-notice">
              <strong>{copy.keyMissingTitle}</strong>
              <p>{copy.keyMissingBody}</p>
            </aside>
          )}

          {result.ai_status === 'provider_error' && result.ai_error && (
            <aside className="event-analyst-error-notice" role="alert" data-testid="gemini-error-notice">
              <strong>
                {Object.hasOwn(copy.providerErrorTitles, result.ai_error.code)
                  ? copy.providerErrorTitles[result.ai_error.code as keyof typeof copy.providerErrorTitles]
                  : copy.providerErrorTitles.gemini_unavailable}
              </strong>
              <p className="event-analyst-error-meta">
                {result.ai_error.http_status != null && <span>HTTP {result.ai_error.http_status}</span>}
                <span>{result.ai_error.code}</span>
                {(result.ai_error.model ?? result.model) && <span>model: {result.ai_error.model ?? result.model}</span>}
              </p>
              {result.ai_error.detail && (
                <p className="event-analyst-error-detail">{result.ai_error.detail}</p>
              )}
              <p>{copy.providerErrorFallbackNote}</p>
            </aside>
          )}

          {result.analysis && (
            <div className="analyst-findings">
              <div className={`analyst-executive ${result.analysis.abstained ? 'is-abstained' : ''}`}>
                {result.analysis.abstained && <span className="abstained-pill">{copy.abstainedBadge}</span>}
                <h4>{result.analysis.headline}</h4>
                <p>{result.analysis.summary}</p>
              </div>

              {result.analysis.divergence_or_lag_insight && (
                <div className="analyst-divergence-box">
                  <h5>{copy.divergenceHeading}</h5>
                  <p>{result.analysis.divergence_or_lag_insight}</p>
                </div>
              )}

              {result.analysis.hypotheses.length > 0 && (
                <div className="analyst-hypotheses">
                  <h5>{copy.hypothesesHeading}</h5>
                  <ol className="analyst-hypothesis-list">
                    {result.analysis.hypotheses.map((hyp, idx) => (
                      <li key={idx} className="analyst-hypothesis" data-testid="verified-hypothesis">
                        <span className="relationship-badge">{copy.relationships[hyp.relationship]}</span>
                        <p className="hypothesis-claim">{hyp.claim}</p>
                        <div className="source-pill-row">
                          {hyp.sources.map(renderSourcePill)}
                        </div>
                      </li>
                    ))}
                  </ol>
                </div>
              )}

              <div className="analyst-uncertainty">
                <p className="non-causation-badge" data-testid="non-causation-badge">
                  {result.analysis.non_causation_notice}
                </p>
                <h5>{copy.uncertaintyHeading}</h5>
                <p>{result.analysis.uncertainty_note}</p>
              </div>

              {result.analysis.follow_up_questions.length > 0 && (
                <div className="analyst-followups">
                  <h5>{copy.followUpHeading}</h5>
                  <ul>
                    {result.analysis.follow_up_questions.map((q, idx) => (
                      <li key={idx}>
                        <strong>{q.label}</strong>
                        {q.rationale && <span> — {q.rationale}</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {(result.ai_status === 'key_missing' || result.ai_status === 'provider_error') && (
            <p className="non-causation-badge">{result.non_causation_notice}</p>
          )}

          <details
            className="product-disclosure analyst-evidence-drawer"
            open={result.ai_status === 'key_missing' || result.ai_status === 'provider_error'}
          >
            <summary>{fill(copy.evidenceDrawer, {count: String(result.evidence.length)})}</summary>
            {result.evidence.length > 0 ? (
              <ul className="analyst-evidence-list">
                {result.evidence.map(item => (
                  <li key={item.id}>
                    <div className="evidence-item-meta">
                      <span className="source-pill-id">{item.id}</span>
                      <span className="evidence-type-tag">{copy.sourceTypes[item.source_type]}</span>
                      <span>{item.publisher} · {fmtDate(item.published_date)}</span>
                    </div>
                    <a className="entry-link" href={item.url} target="_blank" rel="noopener noreferrer">
                      {item.title} ↗
                    </a>
                    {item.snippet && <p className="evidence-snippet">{item.snippet}</p>}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="result-chart-note">{copy.noEvidence}</p>
            )}
          </details>
        </div>
      )}
    </section>
  );
}
