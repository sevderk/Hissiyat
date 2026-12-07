'use client';

import {useEffect, useState} from 'react';
import {useLocale} from 'next-intl';
import {
  formatSimpleEnginePill,
  formatTechnicalDetailsText,
  isHybridGpuEngine,
  nlpCopy,
  type NlpCapabilities,
  type NlpEngineOption,
  type NlpTelemetry,
} from '@/lib/nlp-telemetry';
import {workspaceRequest} from '@/lib/research-workspace';

let cachedCaps: NlpCapabilities | null = null;
let inflightCaps: Promise<NlpCapabilities | null> | null = null;

function fetchNlpCapabilities(): Promise<NlpCapabilities | null> {
  if (cachedCaps) return Promise.resolve(cachedCaps);
  if (!inflightCaps) {
    inflightCaps = workspaceRequest<{nlp?: NlpCapabilities | null}>('capabilities', {method: 'GET'})
      .then(res => {
        cachedCaps = res?.nlp ?? null;
        return cachedCaps;
      })
      .catch(() => null)
      .finally(() => {
        inflightCaps = null;
      });
  }
  return inflightCaps;
}

export function useWorkspaceNlpCapabilities(): NlpCapabilities | null {
  const [caps, setCaps] = useState<NlpCapabilities | null>(cachedCaps);
  useEffect(() => {
    let alive = true;
    void fetchNlpCapabilities().then(data => {
      if (alive && data) setCaps(data);
    });
    return () => {
      alive = false;
    };
  }, []);
  return caps;
}

export function NlpEngineSelector({
  id,
  value,
  onChange,
  disabled,
}: {
  id: string;
  value: NlpEngineOption;
  onChange: (next: NlpEngineOption) => void;
  disabled?: boolean;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = nlpCopy[locale];
  const caps = useWorkspaceNlpCapabilities();
  const gpuActive = Boolean(caps && isHybridGpuEngine(caps.active_engine) && caps.gpu_available);
  // Collapse legacy `hybrid_gpu` value cleanly into our 2-option selector (`auto` vs `lexical`).
  const normalizedValue: 'auto' | 'lexical' = value === 'lexical' ? 'lexical' : 'auto';

  return (
    <div className="nlp-engine-selector" data-testid="nlp-engine-selector">
      <label htmlFor={id}>
        <span>{copy.selectorLabel}</span>
        <select
          id={id}
          disabled={disabled}
          value={normalizedValue}
          onChange={event => onChange(event.target.value as NlpEngineOption)}
        >
          <option value="auto">
            {gpuActive ? copy.optDeepAi : copy.optAutoBasic}
          </option>
          <option value="lexical">{copy.optFastBasic}</option>
        </select>
      </label>
      {caps && (
        <p className="nlp-selector-hint">
          {gpuActive ? `✦ ${copy.gpuReadyHint}` : `ⓘ ${copy.withoutModelHint}`}
        </p>
      )}
    </div>
  );
}

export function NlpTelemetryBadge({
  telemetry,
  compact = false,
}: {
  telemetry?: NlpTelemetry | null;
  compact?: boolean;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = nlpCopy[locale];
  if (!telemetry) return null;

  const isGpu = Boolean(telemetry.gpu_accelerated && isHybridGpuEngine(telemetry.engine));
  const primaryLabel = formatSimpleEnginePill(telemetry, locale);
  const techDetails = formatTechnicalDetailsText(telemetry, locale);
  const fallbackKey = (telemetry.fallback_reason ?? '') as keyof typeof copy.fallbacks;
  const fallbackHint = !isGpu && telemetry.fallback_reason
    ? (copy.fallbacks[fallbackKey] ?? copy.fallbacks.default)
    : null;

  return (
    <div
      className={`nlp-telemetry-bar ${compact ? 'is-compact' : ''}`}
      data-testid="nlp-telemetry-badge"
    >
      <span
        className={`pill-badge nlp-engine-badge ${isGpu ? 'is-gpu' : 'is-cpu'}`}
        data-testid="nlp-engine-pill"
      >
        {primaryLabel}
      </span>
      <details className="nlp-tech-details" data-testid="nlp-tech-details">
        <summary className="nlp-tech-summary">ⓘ {copy.techToggle}</summary>
        <div className="nlp-tech-popover">
          <span className="nlp-tech-line">{techDetails}</span>
          {fallbackHint && <span className="nlp-fallback-hint">{fallbackHint}</span>}
        </div>
      </details>
    </div>
  );
}
