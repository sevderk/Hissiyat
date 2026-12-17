'use client';

import {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {useLocale} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {liveDiscourseCopy, type HissiyatDimensionId} from '@/lib/live-discourse';
import {
  PULSE_REGIONS,
  annualPeriodYear,
  formatPulseMonthShort,
  formatPulsePeriodOptionLabel,
  formatPulseShortDate,
  formatPulseViews,
  isAnnualPeriod,
  pulseCompareTopicsHref,
  pulseCopy,
  pulseRegionMeta,
  pulseUnified360Href,
  splitLabeledBullet,
  type PulseAnnualBriefResponse,
  type PulseBoardResponse,
  type PulseExplainResponse,
  type PulseRegionId,
  type PulseStreamResponse,
  type PulseTopicItem,
} from '@/lib/monthly-pulse';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError} from '@/lib/research-workspace';
import {ExcerptTranslateControl, useExcerptTranslation} from './excerpt-translator';
import {NlpTelemetryBadge} from './nlp-telemetry';

function fill(template: string, values: Record<string, string>) {
  return template.replace(/\{([a-zA-Z]+)\}/g, (match, key: string) => values[key] ?? match);
}

function PulseIcon({kind}: {kind: 'search' | 'chat' | 'slides' | 'shield' | 'lock' | 'spark' | 'calendar' | 'document'}) {
  const props = {
    width: 14,
    height: 14,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.75,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true as const,
    className: 'pulse-inline-icon',
  };
  if (kind === 'chat') {
    return <svg {...props}><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></svg>;
  }
  if (kind === 'slides') {
    return <svg {...props}><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8M12 16v4" /></svg>;
  }
  if (kind === 'shield') {
    return <svg {...props}><path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z" /></svg>;
  }
  if (kind === 'lock') {
    return <svg {...props}><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>;
  }
  if (kind === 'spark') {
    return <svg {...props}><path d="M3 17l6-6 4 4 8-8" /><path d="M15 7h6v6" /></svg>;
  }
  if (kind === 'calendar') {
    return <svg {...props}><rect x="3" y="4" width="18" height="18" rx="2" /><path d="M16 2v4M8 2v4M3 10h18" /></svg>;
  }
  if (kind === 'document') {
    return <svg {...props}><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><path d="M14 2v6h6M8 13h8M8 17h6" /></svg>;
  }
  return <svg {...props}><circle cx="11" cy="11" r="7" /><path d="M21 21l-4.35-4.35" /></svg>;
}

function PulseSparkline({
  values,
  trendsValues,
  color,
  large = false,
}: {
  values: number[];
  trendsValues?: number[];
  color: string;
  large?: boolean;
}) {
  const safe = values.length > 0 ? values : [0, 0];
  const max = Math.max(1, ...safe);
  const min = Math.min(...safe);
  const span = Math.max(1, max - min);
  const width = large ? 380 : 180;
  const height = large ? 92 : 44;
  const padX = 6;
  const padY = 8;
  const coords = safe.map((v, i) => {
    const x = padX + (i / Math.max(1, safe.length - 1)) * (width - padX * 2);
    const y = padY + (1 - (v - min) / span) * (height - padY * 2);
    return {x, y, v};
  });
  const peakIdx = coords.reduce((best, cur, idx, arr) => (cur.v > arr[best].v ? idx : best), 0);
  const line = coords.map((pt, i) => `${i === 0 ? 'M' : 'L'}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(' ');
  const area = `${line} L${coords[coords.length - 1].x.toFixed(1)},${height} L${coords[0].x.toFixed(1)},${height} Z`;
  const peak = coords[peakIdx];

  let trendsLine = '';
  if (trendsValues && trendsValues.length >= 2) {
    const tMax = Math.max(1, ...trendsValues);
    const tMin = Math.min(...trendsValues);
    const tSpan = Math.max(1, tMax - tMin);
    trendsLine = trendsValues
      .map((v, i) => {
        const x = padX + (i / Math.max(1, trendsValues.length - 1)) * (width - padX * 2);
        const y = padY + (1 - (v - tMin) / tSpan) * (height - padY * 2);
        return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  }

  return (
    <svg
      className={large ? 'pulse-sparkline is-large' : 'pulse-sparkline'}
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden="true"
    >
      <path d={area} fill={color} fillOpacity="0.14" />
      <path d={line} fill="none" stroke={color} strokeWidth={large ? '2.8' : '2.1'} strokeLinecap="round" strokeLinejoin="round" />
      {trendsLine && (
        <path
          d={trendsLine}
          fill="none"
          stroke="#F59E0B"
          strokeWidth={large ? '2.1' : '1.6'}
          strokeDasharray="4 3"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeOpacity="0.92"
        />
      )}
      {peak && (
        <>
          <circle cx={peak.x} cy={peak.y} r={large ? '6.5' : '4.8'} fill={color} fillOpacity="0.25" />
          <circle cx={peak.x} cy={peak.y} r={large ? '3.4' : '2.4'} fill={color} />
        </>
      )}
    </svg>
  );
}

export function MonthlyPulseStudio() {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = pulseCopy[uiLocale];
  const dCopy = liveDiscourseCopy[uiLocale];

  const [region, setRegion] = useState<PulseRegionId>(uiLocale === 'tr' ? 'TR' : 'global');
  const [period, setPeriod] = useState<string>('last30');
  const [lastMonthlyPeriod, setLastMonthlyPeriod] = useState<string>('last30');
  const [lastYearlyPeriod, setLastYearlyPeriod] = useState<string>('year-2026');
  const [viewMode, setViewMode] = useState<'grid' | 'wrapped'>('grid');
  const [slideIdx, setSlideIdx] = useState<number>(0);

  const [board, setBoard] = useState<PulseBoardResponse | null>(null);
  const [boardBusy, setBoardBusy] = useState<boolean>(true);
  const [boardErr, setBoardErr] = useState<string>('');

  const [openExplainTopic, setOpenExplainTopic] = useState<string | null>(null);
  const [explains, setExplains] = useState<Record<string, PulseExplainResponse>>({});
  const [explainBusyKey, setExplainBusyKey] = useState<string | null>(null);
  const [explainErr, setExplainErr] = useState<Record<string, string>>({});

  const [annualBriefs, setAnnualBriefs] = useState<Record<string, PulseAnnualBriefResponse>>({});
  const [annualBriefOpen, setAnnualBriefOpen] = useState<boolean>(false);
  const [annualBriefBusy, setAnnualBriefBusy] = useState<boolean>(false);
  const [annualBriefErr, setAnnualBriefErr] = useState<string>('');

  const [streamTopic, setStreamTopic] = useState<string | null>(null);
  const [streams, setStreams] = useState<Record<string, PulseStreamResponse>>({});
  const [streamBusy, setStreamBusy] = useState<boolean>(false);
  const [streamErr, setStreamErr] = useState<string>('');

  const [selectedCompare, setSelectedCompare] = useState<string[]>([]);
  const streamSectionRef = useRef<HTMLElement | null>(null);

  const isYearly = isAnnualPeriod(period);
  const activeYear = annualPeriodYear(period);

  const selectPeriod = useCallback((nextPeriod: string) => {
    setPeriod(nextPeriod);
    if (isAnnualPeriod(nextPeriod)) {
      setLastYearlyPeriod(nextPeriod);
    } else {
      setLastMonthlyPeriod(nextPeriod);
    }
    setAnnualBriefOpen(false);
    setAnnualBriefErr('');
  }, []);

  const loadBoard = useCallback(async (reg: PulseRegionId, per: string, loc: 'tr' | 'en', signal?: AbortSignal) => {
    setBoardBusy(true);
    setBoardErr('');
    try {
      const qs = new URLSearchParams({region: reg, period: per, locale: loc});
      const res = await workspaceRequest<PulseBoardResponse>(`pulse?${qs.toString()}`, {
        method: 'GET',
        signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(36000)]) : AbortSignal.timeout(36000),
      });
      if (!signal?.aborted) {
        setBoard(res);
        setOpenExplainTopic(null);
        setSelectedCompare([]);
        setSlideIdx(0);
        if (res.topics.length > 0) {
          setStreamTopic(res.topics[0].topic);
        } else {
          setStreamTopic(null);
        }
      }
    } catch (failure) {
      if (!signal?.aborted) {
        setBoardErr(failure instanceof WorkspaceError ? failure.message : 'backend_unavailable');
      }
    } finally {
      if (!signal?.aborted) {
        setBoardBusy(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadBoard(region, period, uiLocale, controller.signal);
    return () => controller.abort();
  }, [region, period, uiLocale, loadBoard]);

  // Keyboard navigation in Wrapped Story Deck mode
  useEffect(() => {
    if (viewMode !== 'wrapped') return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'ArrowRight') setSlideIdx(i => Math.min(4, i + 1));
      if (event.key === 'ArrowLeft') setSlideIdx(i => Math.max(0, i - 1));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [viewMode]);

  const explainCacheKey = (topic: string) => `${region}:${period}:${uiLocale}:${topic}`;

  async function toggleExplain(item: PulseTopicItem) {
    const key = explainCacheKey(item.topic);
    if (openExplainTopic === item.topic && explains[key]) {
      setOpenExplainTopic(null);
      return;
    }
    setOpenExplainTopic(item.topic);
    if (explains[key] || explainBusyKey === key) return;
    setExplainBusyKey(key);
    setExplainErr(prev => ({...prev, [key]: ''}));
    try {
      const res = await workspaceRequest<PulseExplainResponse>('pulse/explain', {
        method: 'POST',
        data: {
          topic: item.topic,
          wiki_article: item.wiki_article,
          region,
          period,
          locale: uiLocale,
          peak_date: item.peak_date,
        },
        signal: AbortSignal.timeout(50000),
      });
      setExplains(prev => ({...prev, [key]: res}));
    } catch (failure) {
      setExplainErr(prev => ({
        ...prev,
        [key]: failure instanceof WorkspaceError ? failure.message : 'backend_unavailable',
      }));
    } finally {
      setExplainBusyKey(curr => (curr === key ? null : curr));
    }
  }

  async function loadStreamForTopic(topic: string, scrollIntoView = false) {
    setStreamTopic(topic);
    if (scrollIntoView) {
      streamSectionRef.current?.scrollIntoView({behavior: 'smooth', block: 'start'});
    }
    const lang = pulseRegionMeta(region).defaultLang;
    const sKey = `${lang}:${uiLocale}:${topic}`;
    if (streams[sKey]) {
      setStreamErr('');
      return;
    }
    setStreamBusy(true);
    setStreamErr('');
    try {
      const res = await workspaceRequest<PulseStreamResponse>('pulse/stream', {
        method: 'POST',
        data: {topic, language: lang, locale: uiLocale, limit: 5},
        signal: AbortSignal.timeout(64000),
      });
      setStreams(prev => ({...prev, [sKey]: res}));
    } catch (failure) {
      setStreamErr(failure instanceof WorkspaceError ? failure.message : 'backend_unavailable');
    } finally {
      setStreamBusy(false);
    }
  }

  function toggleCompareTopic(topic: string) {
    setSelectedCompare(prev => {
      if (prev.includes(topic)) return prev.filter(t => t !== topic);
      if (prev.length >= 4) return prev;
      return [...prev, topic];
    });
  }

  const annualBriefKey = `${region}:${period}:${uiLocale}`;
  const activeAnnualBrief = isYearly ? annualBriefs[annualBriefKey] ?? null : null;

  async function handleGenerateAnnualBrief() {
    if (!isYearly || !board) return;
    if (activeAnnualBrief) {
      setAnnualBriefOpen(prev => !prev);
      return;
    }
    setAnnualBriefOpen(true);
    setAnnualBriefBusy(true);
    setAnnualBriefErr('');
    try {
      const res = await workspaceRequest<PulseAnnualBriefResponse>('pulse/annual-brief', {
        method: 'POST',
        data: {
          region,
          period,
          locale: uiLocale,
          top_topics: board.topics.slice(0, 10).map(t => ({
            rank: t.rank,
            topic: t.topic,
            category: t.category,
            category_label_tr: t.category_label_tr,
            category_label_en: t.category_label_en,
            summary: (t.summary ?? '').slice(0, 180),
            views_total: t.views_total,
            months_active: t.months_active ?? 1,
            months_covered: t.months_covered ?? 12,
            peak_date: t.peak_date ?? '',
            peak_month: t.peak_month ?? '',
            peak_month_label_tr: t.peak_month_label_tr ?? '',
            peak_month_label_en: t.peak_month_label_en ?? '',
          })),
          monthly_timeline: (board.monthly_timeline ?? []).map(m => ({
            month_key: m.month_key,
            month_label_tr: m.month_label_tr,
            month_label_en: m.month_label_en,
            topic: m.topic,
            views_total: m.views_total,
          })),
        },
        signal: AbortSignal.timeout(30000),
      });
      setAnnualBriefs(prev => ({...prev, [annualBriefKey]: res}));
    } catch (failure) {
      setAnnualBriefErr(failure instanceof WorkspaceError ? failure.message : 'backend_unavailable');
    } finally {
      setAnnualBriefBusy(false);
    }
  }

  const topics = useMemo(() => board?.topics ?? [], [board]);
  const monthlyTimeline = useMemo(() => board?.monthly_timeline ?? [], [board]);
  const top1 = topics[0] ?? null;
  const activeRegionLabel = board ? (uiLocale === 'tr' ? board.region_label_tr : board.region_label_en) : pulseRegionMeta(region).label[uiLocale];
  const activePeriodLabel = board ? (uiLocale === 'tr' ? board.period_label_tr : board.period_label_en) : formatPulsePeriodOptionLabel(period, uiLocale);
  const activeWikiSource = board ? (uiLocale === 'tr' ? board.wiki_source_label_tr : board.wiki_source_label_en) : '';

  const availablePeriods = useMemo(() => {
    const raw = board?.available_periods ?? [
      {id: 'last30', granularity: 'monthly' as const, label_tr: 'Son 30 Gün', label_en: 'Last 30 Days'},
      {id: 'year-2026', granularity: 'yearly' as const, label_tr: '2026 Yıllık Özet', label_en: 'Year 2026'},
      {id: 'year-2025', granularity: 'yearly' as const, label_tr: '2025 Yılı', label_en: 'Year 2025'},
    ];
    return raw.map(p => ({
      ...p,
      granularity: p.granularity ?? (isAnnualPeriod(p.id) ? 'yearly' : 'monthly'),
    }));
  }, [board]);

  const monthlyPeriods = useMemo(() => {
    const base = availablePeriods.filter(p => p.granularity === 'monthly');
    if (!isYearly && !base.some(p => p.id === period)) {
      return [
        ...base,
        {
          id: period,
          granularity: 'monthly' as const,
          label_tr: formatPulsePeriodOptionLabel(period, 'tr'),
          label_en: formatPulsePeriodOptionLabel(period, 'en'),
        },
      ];
    }
    return base;
  }, [availablePeriods, isYearly, period]);

  const yearlyPeriods = useMemo(
    () => availablePeriods.filter(p => p.granularity === 'yearly'),
    [availablePeriods],
  );

  const visiblePeriods = isYearly ? yearlyPeriods : monthlyPeriods;

  const switchGranularity = (target: 'monthly' | 'yearly') => {
    if (target === 'yearly') {
      if (isYearly) return;
      const fallback = yearlyPeriods[0]?.id ?? 'year-2026';
      selectPeriod(yearlyPeriods.some(p => p.id === lastYearlyPeriod) ? lastYearlyPeriod : fallback);
    } else {
      if (!isYearly) return;
      selectPeriod(lastMonthlyPeriod || 'last30');
    }
  };

  const streamLang = pulseRegionMeta(region).defaultLang;
  const activeStreamData = streamTopic ? streams[`${streamLang}:${uiLocale}:${streamTopic}`] ?? null : null;
  const streamExcerptTexts = useMemo(
    () => (activeStreamData?.excerpts ?? []).map(ex => ex.excerpt),
    [activeStreamData],
  );
  const streamTranslation = useExcerptTranslation({
    texts: streamExcerptTexts,
    uiLocale,
    declaredLang: activeStreamData?.language ?? streamLang,
  });

  const renderExplainPanel = (item: PulseTopicItem) => {
    const key = explainCacheKey(item.topic);
    const data = explains[key];
    const busy = explainBusyKey === key;
    const err = explainErr[key];

    return (
      <div className="pulse-explain-drawer" data-testid={`pulse-explain-${item.rank}`}>
        {busy && (
          <p className="event-analyst-status" role="status">
            <span className="event-analyst-pulse" aria-hidden="true" />
            <span>{copy.whyLoading}</span>
          </p>
        )}
        {err && <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[uiLocale], err)}</p>}
        {data && (
          <>
            <div className="pulse-why-box">
              <div className="pulse-why-head">
                <strong className="pulse-icon-label"><PulseIcon kind="search" /> {copy.whyHeading}</strong>
                {data.ai_status === 'verified' && data.model_used && (
                  <span className="pulse-ai-chip">{data.model_used}</span>
                )}
              </div>
              <p className="pulse-why-text">{data.why_spiked}</p>
              {data.evidence_cards.length > 0 && (
                <div className="pulse-evidence-block">
                  <span className="pulse-sub-label">{copy.evidenceHeading}:</span>
                  <div className="pulse-evidence-chips">
                    {data.evidence_cards.map(ev => (
                      <a
                        key={ev.id}
                        href={ev.url}
                        target="_blank"
                        rel="noreferrer"
                        className="pulse-evidence-chip"
                        title={`${ev.title} (${ev.publisher})`}
                      >
                        <strong>[{ev.id}]</strong>
                        <span>{ev.publisher}</span>
                        <small>{formatPulseShortDate(ev.published_date, uiLocale)}</small>
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="pulse-ripple-box">
              <strong className="pulse-ripple-title">↗ {copy.rippleHeading}</strong>
              {data.ripple_concepts.length === 0 ? (
                <p className="result-chart-note">{copy.rippleEmpty}</p>
              ) : (
                <div className="pulse-ripple-grid">
                  {data.ripple_concepts.map(rip => (
                    <div key={rip.concept} className="pulse-ripple-card">
                      <div className="pulse-ripple-flow">
                        <span className="pulse-ripple-origin">{item.topic}</span>
                        <span className="pulse-ripple-arrow" aria-hidden="true">──▶</span>
                        <strong className="pulse-ripple-target">{rip.concept}</strong>
                      </div>
                      <div className="pulse-ripple-metrics">
                        <span className="pulse-surge-pill">
                          {rip.lift_pct > 0
                            ? `+${rip.lift_pct}% · ${rip.surge_ratio}×`
                            : `${rip.surge_ratio}× ${copy.ripplePeakUnit}`}
                        </span>
                        <span className="pulse-timing-pill">{copy.timingLabels[rip.timing_relation]}</span>
                        <span className="pulse-views-mini">
                          {formatPulseViews(rip.views_total, uiLocale)} {copy.viewsUnit}
                        </span>
                      </div>
                      <p className="pulse-ripple-note">{rip.explanation}</p>
                      <div className="pulse-ripple-actions">
                        <Link
                          className="entry-link"
                          href={pulseCompareTopicsHref([item.topic, rip.concept], region)}
                        >
                          {copy.rippleCompare}
                        </Link>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <p className="pulse-caveat-note">ⓘ {data.caveat}</p>
          </>
        )}
      </div>
    );
  };

  return (
    <div className="pulse-studio-shell" data-testid="monthly-pulse-studio">
      {/* Editorial Pulse Hero Banner */}
      <header className="pulse-hero">
        <div className="pulse-hero-top">
          <p className="obs-eyebrow">{isYearly ? copy.eyebrowYearly : copy.eyebrow}</p>
          <div className="pulse-hero-badges">
            {board?.trends_enriched && (
              <span className="pulse-dual-badge" data-testid="pulse-dual-source-badge">
                {copy.dualSourceBadge}
              </span>
            )}
            {activeWikiSource && <span className="pulse-source-pill">{activeWikiSource}</span>}
          </div>
        </div>
        <h1>
          {isYearly
            ? `${activeYear} ${copy.titleYearly}`
            : `${activePeriodLabel} ${copy.title}`}{' '}
          · <span className="pulse-hero-accent">{activeRegionLabel}</span>
        </h1>
        <p className="pulse-hero-sub">{isYearly ? copy.subtitleYearly : copy.subtitle}</p>

        {/* Controls Bar: Regions + Granularity + Periods + Grid/Wrapped View Toggle */}
        <div className="pulse-controls-bar">
          <div className="pulse-pill-row" role="group" aria-label={copy.regionLabel}>
            {PULSE_REGIONS.map(opt => (
              <button
                key={opt.id}
                type="button"
                className={region === opt.id ? 'history-pill is-active' : 'history-pill'}
                aria-pressed={region === opt.id}
                onClick={() => {setRegion(opt.id); setAnnualBriefOpen(false); setAnnualBriefErr('');}}
              >
                <span className="pulse-iso-tag" aria-hidden="true">{opt.isoCode}</span> {opt.label[uiLocale]}
              </button>
            ))}
          </div>

          <div className="pulse-controls-right">
            <div className="pulse-granularity-seg" role="group" aria-label={copy.granularityLabel} data-testid="pulse-granularity-switch">
              <button
                type="button"
                className={!isYearly ? 'pulse-seg-btn is-active' : 'pulse-seg-btn'}
                aria-pressed={!isYearly}
                onClick={() => switchGranularity('monthly')}
              >
                {copy.granularityMonthly}
              </button>
              <button
                type="button"
                className={isYearly ? 'pulse-seg-btn is-active' : 'pulse-seg-btn'}
                aria-pressed={isYearly}
                onClick={() => switchGranularity('yearly')}
              >
                {copy.granularityYearly}
              </button>
            </div>

            <div className="pulse-pill-row" role="group" aria-label={copy.periodLabel}>
              {visiblePeriods.map(p => (
                <button
                  key={p.id}
                  type="button"
                  className={period === p.id ? 'history-pill is-active' : 'history-pill'}
                  aria-pressed={period === p.id}
                  onClick={() => selectPeriod(p.id)}
                >
                  {uiLocale === 'tr' ? p.label_tr : p.label_en}
                </button>
              ))}
            </div>

            <div className="pulse-view-toggle" role="tablist" aria-label="View mode">
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === 'grid'}
                className={viewMode === 'grid' ? 'entry-action' : 'product-secondary'}
                onClick={() => setViewMode('grid')}
              >
                {copy.viewGrid}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === 'wrapped'}
                className={viewMode === 'wrapped' ? 'entry-action pulse-icon-btn' : 'product-secondary pulse-icon-btn'}
                onClick={() => {setViewMode('wrapped'); setSlideIdx(0);}}
              >
                <PulseIcon kind="slides" /> {copy.viewWrapped}
              </button>
            </div>
          </div>
        </div>
      </header>

      {boardBusy && (
        <div className="product-result-card pulse-loading-card" role="status">
          <span className="event-analyst-pulse" aria-hidden="true" />
          <span>{isYearly ? copy.loadingYearlyBoard : copy.loadingBoard}</span>
        </div>
      )}

      {!boardBusy && boardErr && (
        <div className="product-result-card">
          <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[uiLocale], boardErr)}</p>
          <button type="button" className="product-secondary" onClick={() => void loadBoard(region, period, uiLocale)}>
            {copy.retry}
          </button>
        </div>
      )}

      {!boardBusy && !boardErr && board && topics.length === 0 && (
        <div className="product-result-card">
          <p className="entry-note">{copy.emptyBoard}</p>
        </div>
      )}

      {!boardBusy && !boardErr && board && topics.length > 0 && (
        <>
          {/* Highlights Strip (Monthly or Annual) */}
          <section className="pulse-highlights-grid" aria-label="Highlights">
            <div className="pulse-highlight-card is-top">
              <span className="pulse-hl-label">{isYearly ? copy.statYearTopTopic : copy.statTopTopic}</span>
              <strong className="pulse-hl-value">{board.headline_stats.top_topic?.topic ?? '—'}</strong>
              <small className="pulse-hl-meta" title={copy.fusionScoreTooltip}>
                {board.headline_stats.top_topic
                  ? [
                      `${copy.wikiLabel} ${formatPulseViews(board.headline_stats.top_topic.views_total, uiLocale)}`,
                      isYearly && board.headline_stats.top_topic.months_active
                        ? fill(copy.monthsActiveOf, {
                            active: String(board.headline_stats.top_topic.months_active),
                            total: String(board.headline_stats.top_topic.months_covered ?? 12),
                          })
                        : null,
                      board.headline_stats.top_topic.trends_peak
                        ? `${copy.trendsLabel} ${Math.round(board.headline_stats.top_topic.trends_peak)}`
                        : null,
                    ].filter(Boolean).join(' · ')
                  : '—'}
              </small>
            </div>

            {isYearly && board.headline_stats.most_persistent_topic ? (
              <div className="pulse-highlight-card is-surge">
                <span className="pulse-hl-label">{copy.statMostPersistent}</span>
                <strong className="pulse-hl-value">{board.headline_stats.most_persistent_topic.topic}</strong>
                <small className="pulse-hl-meta">
                  {fill(copy.monthsActiveOf, {
                    active: String(board.headline_stats.most_persistent_topic.months_active),
                    total: String(board.headline_stats.most_persistent_topic.months_covered),
                  })}{' '}
                  · {uiLocale === 'tr'
                    ? board.headline_stats.most_persistent_topic.persistence_label_tr
                    : board.headline_stats.most_persistent_topic.persistence_label_en}
                </small>
              </div>
            ) : (
              <div className="pulse-highlight-card is-surge">
                <span className="pulse-hl-label">{copy.statFastest}</span>
                <strong className="pulse-hl-value">{board.headline_stats.fastest_rising?.topic ?? '—'}</strong>
                <small className="pulse-hl-meta">
                  {board.headline_stats.fastest_rising
                    ? `${board.headline_stats.fastest_rising.surge_ratio}× · ${formatPulseShortDate(board.headline_stats.fastest_rising.peak_date, uiLocale)}`
                    : '—'}
                </small>
              </div>
            )}

            <div className="pulse-highlight-card is-dna">
              <span className="pulse-hl-label">{copy.statCategoryDna}</span>
              <div className="pulse-dna-bar" role="img" aria-label={copy.statCategoryDna}>
                {board.headline_stats.category_mix.map(slice => (
                  <span
                    key={slice.id}
                    style={{width: `${slice.share_percent}%`, background: slice.color}}
                    title={`${uiLocale === 'tr' ? slice.label_tr : slice.label_en}: ${slice.share_percent}%`}
                  />
                ))}
              </div>
              <div className="pulse-dna-legend">
                {board.headline_stats.category_mix.slice(0, 3).map(slice => (
                  <span key={slice.id}>
                    <i className="obs-dot" style={{background: slice.color}} aria-hidden="true" />
                    {uiLocale === 'tr' ? slice.label_tr : slice.label_en} {Math.round(slice.share_percent)}%
                  </span>
                ))}
              </div>
            </div>

            <div className="pulse-highlight-card is-total">
              <span className="pulse-hl-label">{copy.statTotalViews}</span>
              <strong className="pulse-hl-value">{formatPulseViews(board.headline_stats.total_views, uiLocale)}</strong>
              <small className="pulse-hl-meta">
                {isYearly && (board.headline_stats.months_covered_label_tr || board.headline_stats.months_covered_label_en)
                  ? `${uiLocale === 'tr' ? board.headline_stats.months_covered_label_tr : board.headline_stats.months_covered_label_en} · Top ${board.headline_stats.topic_count}`
                  : `${board.start} – ${board.end} · Top ${board.headline_stats.topic_count}`}
              </small>
            </div>
          </section>

          {/* Interactive Month-by-Month 12-Month Timeline Strip (Yearly Mode) */}
          {isYearly && monthlyTimeline.length > 0 && viewMode === 'grid' && (
            <section className="product-result-card pulse-timeline-section" data-testid="pulse-monthly-timeline">
              <div className="pulse-timeline-head">
                <div>
                  <h2 className="pulse-icon-label">
                    <PulseIcon kind="calendar" /> {fill(copy.timelineHeading, {year: activeYear})}
                  </h2>
                  <p className="result-chart-note">{copy.timelineSubtitle}</p>
                </div>
              </div>
              <div className="pulse-timeline-grid">
                {monthlyTimeline.map(item => (
                  <button
                    key={item.month_key}
                    type="button"
                    className="pulse-timeline-card"
                    data-testid={`pulse-timeline-${item.month_key}`}
                    onClick={() => selectPeriod(item.month_key)}
                    title={`${uiLocale === 'tr' ? item.month_label_tr : item.month_label_en} · ${item.topic}`}
                  >
                    <div className="pulse-timeline-top">
                      <span className="pulse-timeline-month">
                        {uiLocale === 'tr' ? item.month_short_tr : item.month_short_en}
                      </span>
                      <i className="obs-dot" style={{background: item.category_color}} aria-hidden="true" />
                    </div>
                    <strong className="pulse-timeline-topic">{item.topic}</strong>
                    <small className="pulse-timeline-views">
                      {formatPulseViews(item.views_total, uiLocale)} {copy.viewsUnit}
                    </small>
                  </button>
                ))}
              </div>
            </section>
          )}

          {/* On-Demand Annual Editorial Synthesis Bar (Yearly Mode) */}
          {isYearly && viewMode === 'grid' && (
            <section className="product-result-card pulse-annual-brief-bar" data-testid="pulse-annual-brief">
              <div className="pulse-annual-brief-head">
                <div>
                  <h2 className="pulse-icon-label">
                    <PulseIcon kind="document" /> {fill(copy.annualBriefHeading, {year: activeYear})}
                  </h2>
                  <p className="result-chart-note">{copy.annualBriefHint}</p>
                </div>
                <button
                  type="button"
                  className={activeAnnualBrief && annualBriefOpen ? 'product-secondary' : 'entry-action'}
                  disabled={annualBriefBusy}
                  onClick={() => void handleGenerateAnnualBrief()}
                  data-testid="pulse-annual-brief-btn"
                >
                  {annualBriefBusy
                    ? copy.annualBriefLoading
                    : activeAnnualBrief
                      ? (annualBriefOpen ? copy.annualBriefHide : copy.annualBriefShow)
                      : copy.annualBriefBtn}
                </button>
              </div>
              {annualBriefBusy && (
                <p className="event-analyst-status" role="status">
                  <span className="event-analyst-pulse" aria-hidden="true" />
                  <span>{copy.annualBriefLoading}</span>
                </p>
              )}
              {annualBriefErr && (
                <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[uiLocale], annualBriefErr)}</p>
              )}
              {annualBriefOpen && activeAnnualBrief && !annualBriefBusy && (
                <div className="pulse-annual-brief-body" data-testid="pulse-annual-brief-content">
                  <div className="pulse-collective-head">
                    <h3 className="pulse-collective-headline">{activeAnnualBrief.headline}</h3>
                    {activeAnnualBrief.ai_status === 'verified' && activeAnnualBrief.model_used && (
                      <span className="pulse-ai-chip">{activeAnnualBrief.model_used}</span>
                    )}
                  </div>
                  <p className="pulse-collective-summary">{activeAnnualBrief.summary}</p>
                  {activeAnnualBrief.key_arcs.length > 0 && (
                    <ul className="pulse-collective-tensions">
                      {activeAnnualBrief.key_arcs.map((arc, idx) => {
                        const part = splitLabeledBullet(arc);
                        return (
                          <li key={idx}>
                            {part.label ? (
                              <>
                                <strong className="brief-bullet-label">{part.label}:</strong> {part.body}
                              </>
                            ) : (
                              part.body
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  )}
                  {(activeAnnualBrief.evidence_cards?.length ?? 0) > 0 && (
                    <div className="pulse-evidence-block" data-testid="pulse-annual-brief-evidence">
                      <span className="pulse-sub-label">{copy.evidenceHeading}:</span>
                      <div className="pulse-evidence-chips">
                        {(activeAnnualBrief.evidence_cards ?? []).map(ev => (
                          <a
                            key={ev.id}
                            href={ev.url}
                            target="_blank"
                            rel="noreferrer"
                            className="pulse-evidence-chip"
                            title={`${ev.title} (${ev.publisher})`}
                          >
                            <strong>[{ev.id}]</strong>
                            <span>{ev.publisher}</span>
                            <small>{formatPulseShortDate(ev.published_date, uiLocale)}</small>
                          </a>
                        ))}
                      </div>
                    </div>
                  )}
                  <p className="pulse-caveat-note">ⓘ {activeAnnualBrief.caveat}</p>
                </div>
              )}
            </section>
          )}

          {/* Interactive Wrapped Story / Rewind Deck Mode */}
          {viewMode === 'wrapped' && (
            <section className="product-result-card pulse-wrapped-deck" data-testid="pulse-wrapped-deck">
              <div className="pulse-story-progress" role="tablist" aria-label="Wrapped slides">
                {[0, 1, 2, 3, 4].map(idx => (
                  <button
                    key={idx}
                    type="button"
                    role="tab"
                    aria-selected={slideIdx === idx}
                    className={slideIdx === idx ? 'pulse-prog-seg is-active' : idx < slideIdx ? 'pulse-prog-seg is-done' : 'pulse-prog-seg'}
                    aria-label={`Slide ${idx + 1}`}
                    onClick={() => setSlideIdx(idx)}
                  />
                ))}
              </div>

              <div className="pulse-story-stage">
                {slideIdx === 0 && (
                  <div className="pulse-slide">
                    <p className="obs-eyebrow">{isYearly ? copy.annualSlides.s1Eyebrow : copy.wrappedSlides.s1Eyebrow}</p>
                    <h2>
                      {isYearly
                        ? fill(copy.annualSlides.s1Title, {year: activeYear})
                        : fill(copy.wrappedSlides.s1Title, {period: activePeriodLabel})}
                    </h2>
                    <div className="pulse-dna-bar is-tall">
                      {board.headline_stats.category_mix.map(slice => (
                        <span key={slice.id} style={{width: `${slice.share_percent}%`, background: slice.color}} />
                      ))}
                    </div>
                    <ul className="pulse-story-cat-list">
                      {board.headline_stats.category_mix.map(slice => (
                        <li key={slice.id}>
                          <i className="obs-dot" style={{background: slice.color}} aria-hidden="true" />
                          <strong>{uiLocale === 'tr' ? slice.label_tr : slice.label_en}</strong>
                          <span>{slice.share_percent}% ({slice.count})</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {slideIdx === 1 && top1 && (
                  <div className="pulse-slide">
                    <p className="obs-eyebrow">{isYearly ? copy.annualSlides.s2Eyebrow : copy.wrappedSlides.s2Eyebrow}</p>
                    <h2>{fill(isYearly ? copy.annualSlides.s2Title : copy.wrappedSlides.s2Title, {topic: top1.topic})}</h2>
                    <p className="pulse-slide-summary">{top1.summary}</p>
                    <PulseSparkline values={top1.sparkline} trendsValues={top1.trends_sparkline} color={top1.category_color} large />
                    <div className="pulse-slide-stats">
                      <span
                        className={top1.trends_peak !== null ? 'pulse-signal-pill is-dual' : 'pulse-signal-pill is-wiki'}
                        title={copy.fusionScoreTooltip}
                      >
                        {top1.trends_peak !== null ? copy.dualSignalPill : copy.wikiSurgePill}
                      </span>
                      {isYearly && top1.months_active && (
                        <span className="pulse-persistence-pill">
                          {fill(copy.monthsActiveOf, {
                            active: String(top1.months_active),
                            total: String(top1.months_covered ?? 12),
                          })}{' '}
                          · {uiLocale === 'tr' ? top1.persistence_label_tr : top1.persistence_label_en}
                        </span>
                      )}
                      <span><strong>{copy.wikiLabel} {formatPulseViews(top1.views_total, uiLocale)}</strong> {copy.viewsUnit}</span>
                      {top1.trends_peak !== null && (
                        <span className="pulse-trends-delta">
                          · {copy.trendsLabel} {Math.round(top1.trends_peak)}
                          {top1.trends_delta_pct !== null
                            ? ` (${top1.trends_delta_pct >= 0 ? `+${top1.trends_delta_pct}%` : `${top1.trends_delta_pct}%`})`
                            : ''}
                        </span>
                      )}
                      <span>
                        · {copy.peakLabel}:{' '}
                        <strong>
                          {isYearly && (top1.peak_month_label_tr || top1.peak_month_label_en)
                            ? (uiLocale === 'tr' ? top1.peak_month_label_tr : top1.peak_month_label_en)
                            : formatPulseShortDate(top1.peak_date, uiLocale)}
                        </strong>{' '}
                        ({top1.surge_ratio}×)
                      </span>
                    </div>
                    <div className="product-actions">
                      <button type="button" className="entry-action" onClick={() => void toggleExplain(top1)}>
                        {openExplainTopic === top1.topic ? copy.whyClose : copy.whyBtn}
                      </button>
                      <Link className="product-secondary" href={pulseUnified360Href(top1.topic, top1.wiki_article, region)}>
                        {copy.open360}
                      </Link>
                    </div>
                    {openExplainTopic === top1.topic && renderExplainPanel(top1)}
                  </div>
                )}

                {slideIdx === 2 && (
                  <div className="pulse-slide">
                    {isYearly && monthlyTimeline.length > 0 ? (
                      <>
                        <p className="obs-eyebrow">{copy.annualSlides.s3Eyebrow}</p>
                        <h2>{fill(copy.annualSlides.s3Title, {year: activeYear})}</h2>
                        <div className="pulse-deck-champions-grid">
                          {monthlyTimeline.map(item => (
                            <button
                              key={item.month_key}
                              type="button"
                              className="pulse-timeline-card"
                              onClick={() => {setViewMode('grid'); selectPeriod(item.month_key);}}
                            >
                              <div className="pulse-timeline-top">
                                <span className="pulse-timeline-month">
                                  {uiLocale === 'tr' ? item.month_short_tr : item.month_short_en}
                                </span>
                                <i className="obs-dot" style={{background: item.category_color}} aria-hidden="true" />
                              </div>
                              <strong className="pulse-timeline-topic">{item.topic}</strong>
                              <small className="pulse-timeline-views">
                                {formatPulseViews(item.views_total, uiLocale)} {copy.viewsUnit}
                              </small>
                            </button>
                          ))}
                        </div>
                      </>
                    ) : (
                      <>
                        <p className="obs-eyebrow">{copy.wrappedSlides.s3Eyebrow}</p>
                        <h2>{copy.wrappedSlides.s3Title}</h2>
                        <div className="pulse-podium-grid">
                          {topics.slice(1, 4).map(item => (
                            <div key={item.topic} className="pulse-podium-card">
                              <span className="pulse-rank-badge">#{String(item.rank).padStart(2, '0')}</span>
                              <h3>{item.topic}</h3>
                              <p>{item.summary}</p>
                              <PulseSparkline values={item.sparkline} color={item.category_color} />
                              <small>
                                {formatPulseViews(item.views_total, uiLocale)} {copy.viewsUnit} · {item.surge_ratio}×
                              </small>
                            </div>
                          ))}
                        </div>
                      </>
                    )}
                  </div>
                )}

                {slideIdx === 3 && top1 && (
                  <div className="pulse-slide">
                    {isYearly ? (
                      <>
                        <p className="obs-eyebrow">{copy.annualSlides.s4Eyebrow}</p>
                        <h2>{copy.annualSlides.s4Title}</h2>
                        <div className="pulse-annual-contrast-grid">
                          {board.headline_stats.most_persistent_topic && (
                            <div className="pulse-podium-card">
                              <span className="pulse-persistence-pill">{copy.annualSlides.s4PersistentLabel}</span>
                              <h3>{board.headline_stats.most_persistent_topic.topic}</h3>
                              <p className="pulse-slide-summary">
                                {fill(copy.monthsActiveOf, {
                                  active: String(board.headline_stats.most_persistent_topic.months_active),
                                  total: String(board.headline_stats.most_persistent_topic.months_covered),
                                })}{' '}
                                · {uiLocale === 'tr'
                                  ? board.headline_stats.most_persistent_topic.persistence_label_tr
                                  : board.headline_stats.most_persistent_topic.persistence_label_en}
                              </p>
                              <small>
                                {formatPulseViews(board.headline_stats.most_persistent_topic.views_total, uiLocale)} {copy.viewsUnit}
                              </small>
                            </div>
                          )}
                          {board.headline_stats.fastest_rising && (
                            <div className="pulse-podium-card">
                              <span className="pulse-signal-pill is-wiki">{copy.annualSlides.s4SurgeLabel}</span>
                              <h3>{board.headline_stats.fastest_rising.topic}</h3>
                              <p className="pulse-slide-summary">
                                {board.headline_stats.fastest_rising.surge_ratio}× ·{' '}
                                {uiLocale === 'tr'
                                  ? (board.headline_stats.fastest_rising.peak_month_label_tr ?? formatPulseShortDate(board.headline_stats.fastest_rising.peak_date, 'tr'))
                                  : (board.headline_stats.fastest_rising.peak_month_label_en ?? formatPulseShortDate(board.headline_stats.fastest_rising.peak_date, 'en'))}
                              </p>
                            </div>
                          )}
                        </div>
                      </>
                    ) : (
                      <>
                        <p className="obs-eyebrow">{copy.wrappedSlides.s4Eyebrow}</p>
                        <h2>{fill(copy.wrappedSlides.s4Title, {rank: '01', topic: top1.topic})}</h2>
                        <p className="result-chart-note">{copy.streamIdleHint}</p>
                        <div className="product-actions">
                          <button
                            type="button"
                            className="entry-action"
                            disabled={streamBusy}
                            onClick={() => void loadStreamForTopic(top1.topic, false)}
                          >
                            {streamBusy ? copy.streamLoading : copy.streamLoadBtn}
                          </button>
                        </div>
                        {activeStreamData?.collective_summary && (
                          <div className="pulse-collective-card">
                            <div className="pulse-collective-head">
                              <strong className="pulse-icon-label"><PulseIcon kind="chat" /> {copy.collectiveHeading}</strong>
                              {activeStreamData.collective_summary.model_used && (
                                <span className="pulse-ai-chip">{activeStreamData.collective_summary.model_used}</span>
                              )}
                            </div>
                            <p className="pulse-collective-summary">{activeStreamData.collective_summary.summary}</p>
                          </div>
                        )}
                        {activeStreamData && activeStreamData.excerpts.length > 0 && (
                          <ul className="discourse-excerpt-list pulse-slide-excerpts">
                            {activeStreamData.excerpts.slice(0, 3).map(ex => (
                              <li key={ex.id} className="discourse-excerpt-card">
                                <div className="discourse-excerpt-meta">
                                  <span className="discourse-source-tag">{dCopy.sourceNames[ex.source] ?? ex.source}</span>
                                  <span className="discourse-excerpt-date">{formatPulseShortDate(ex.published_at, uiLocale)}</span>
                                  {ex.dimensions.map(dim => (
                                    <span key={dim} className={`hissiyat-pill is-${dim}`}>
                                      {dCopy.dimensions[dim]?.label ?? dim}
                                    </span>
                                  ))}
                                </div>
                                <p className="discourse-excerpt-body">{ex.excerpt}</p>
                              </li>
                            ))}
                          </ul>
                        )}
                      </>
                    )}
                  </div>
                )}

                {slideIdx === 4 && (
                  <div className="pulse-slide is-cta">
                    <p className="obs-eyebrow">{isYearly ? copy.annualSlides.s5Eyebrow : copy.wrappedSlides.s5Eyebrow}</p>
                    <h2>{isYearly ? fill(copy.annualSlides.s5Title, {year: activeYear}) : copy.wrappedSlides.s5Title}</h2>
                    <p className="pulse-slide-summary">{isYearly ? copy.annualSlides.s5Body : copy.wrappedSlides.s5Body}</p>
                    {topics.length >= 2 && (
                      <div className="product-actions">
                        <Link
                          className="entry-action"
                          href={pulseCompareTopicsHref(topics.slice(0, Math.min(3, topics.length)).map(t => t.topic), region)}
                        >
                          {isYearly ? copy.annualSlides.s5Cta : copy.wrappedSlides.s5Cta}
                        </Link>
                        <button type="button" className="product-secondary" onClick={() => setViewMode('grid')}>
                          {copy.viewGrid}
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="pulse-story-nav">
                <button
                  type="button"
                  className="product-secondary"
                  disabled={slideIdx === 0}
                  onClick={() => setSlideIdx(i => Math.max(0, i - 1))}
                >
                  {copy.wrappedPrev}
                </button>
                <span className="pulse-story-counter">
                  {fill(copy.wrappedSlideOf, {current: String(slideIdx + 1), total: '5'})}
                </span>
                <button
                  type="button"
                  className="product-secondary"
                  disabled={slideIdx === 4}
                  onClick={() => setSlideIdx(i => Math.min(4, i + 1))}
                >
                  {copy.wrappedNext}
                </button>
              </div>
            </section>
          )}

          {/* Studio Grid of Ranked Topic Cards */}
          {viewMode === 'grid' && (
            <>
              <p className="pulse-grid-subtitle" data-testid="pulse-ranking-note">
                {isYearly ? copy.annualRankingSubtitle : copy.rankingSubtitle}
              </p>
              <section className="pulse-topic-grid" aria-label={isYearly ? copy.titleYearly : copy.title} data-testid="pulse-topic-grid">
              {topics.map(item => {
                const isOpen = openExplainTopic === item.topic;
                const isPicked = selectedCompare.includes(item.topic);
                const catLabel = uiLocale === 'tr' ? item.category_label_tr : item.category_label_en;
                const peakDisplay = isYearly && (item.peak_month_label_tr || item.peak_month_label_en)
                  ? (uiLocale === 'tr' ? item.peak_month_label_tr : item.peak_month_label_en)
                  : formatPulseShortDate(item.peak_date, uiLocale);
                const sparkDates = item.sparkline_dates ?? [];
                const axisStart = sparkDates.length >= 3 ? formatPulseMonthShort(sparkDates[0], uiLocale) : null;
                const axisMid = sparkDates.length >= 3 ? formatPulseMonthShort(sparkDates[Math.floor(sparkDates.length / 2)], uiLocale) : null;
                const axisEnd = sparkDates.length >= 3 ? formatPulseMonthShort(sparkDates[sparkDates.length - 1], uiLocale) : null;

                return (
                  <article
                    key={item.topic}
                    className={isOpen ? 'pulse-topic-card is-expanded' : 'pulse-topic-card'}
                    data-testid={`pulse-card-${item.rank}`}
                  >
                    <div className="pulse-card-head">
                      <span className="pulse-rank-badge">#{String(item.rank).padStart(2, '0')}</span>
                      <span className="pulse-cat-pill">
                        <i className="obs-dot" style={{background: item.category_color}} aria-hidden="true" />
                        {catLabel}
                      </span>
                      <span
                        className={item.trends_peak !== null ? 'pulse-signal-pill is-dual' : 'pulse-signal-pill is-wiki'}
                        title={copy.fusionScoreTooltip}
                      >
                        {item.trends_peak !== null ? copy.dualSignalPill : copy.wikiSurgePill}
                      </span>
                      <button
                        type="button"
                        className={isPicked ? 'pulse-compare-toggle is-picked' : 'pulse-compare-toggle'}
                        aria-pressed={isPicked}
                        disabled={!isPicked && selectedCompare.length >= 4}
                        onClick={() => toggleCompareTopic(item.topic)}
                      >
                        {isPicked ? copy.compareSelected : copy.compareCheck}
                      </button>
                    </div>

                    <h2 className="pulse-card-title">{item.topic}</h2>
                    {isYearly && item.months_active && (
                      <div className="pulse-card-persistence-row">
                        <span className={`pulse-persistence-pill is-${item.persistence_tier ?? 'multi_month'}`}>
                          {fill(copy.monthsActiveOf, {
                            active: String(item.months_active),
                            total: String(item.months_covered ?? 12),
                          })}{' '}
                          · {uiLocale === 'tr' ? item.persistence_label_tr : item.persistence_label_en}
                        </span>
                      </div>
                    )}
                    <p className="pulse-card-summary">{item.summary}</p>

                    <div className="pulse-card-visual">
                      <div className="pulse-spark-wrap">
                        <PulseSparkline
                          values={item.sparkline}
                          trendsValues={item.trends_sparkline}
                          color={item.category_color}
                        />
                        {isYearly && axisStart && axisMid && axisEnd && (
                          <span className="pulse-spark-axis" aria-hidden="true">
                            <span>{axisStart}</span>
                            <span>{axisMid}</span>
                            <span>{axisEnd}</span>
                          </span>
                        )}
                        {item.trends_sparkline && item.trends_sparkline.length >= 2 && (
                          <span className="pulse-spark-legend" aria-hidden="true">
                            <span><i style={{background: item.category_color}} />{copy.wikiLabel}</span>
                            <span><i className="is-dashed" />{copy.trendsLabel}</span>
                          </span>
                        )}
                      </div>
                      <div className="pulse-card-metrics">
                        <strong>
                          {copy.wikiLabel} {formatPulseViews(item.views_total, uiLocale)}
                        </strong>
                        <span>
                          {copy.peakLabel}: {peakDisplay} · {item.surge_ratio}×
                        </span>
                        {item.trends_peak !== null ? (
                          <span className="pulse-trends-delta">
                            {copy.trendsLabel} {Math.round(item.trends_peak)}
                            {item.trends_delta_pct !== null
                              ? ` (${item.trends_delta_pct >= 0 ? `+${item.trends_delta_pct}%` : `${item.trends_delta_pct}%`})`
                              : ''}
                          </span>
                        ) : item.trends_delta_pct !== null ? (
                          <span className="pulse-trends-delta">
                            {copy.trendsLabel} {item.trends_delta_pct >= 0 ? `+${item.trends_delta_pct}%` : `${item.trends_delta_pct}%`}
                          </span>
                        ) : null}
                      </div>
                    </div>

                    <div className="pulse-card-actions">
                      <button
                        type="button"
                        className={isOpen ? 'entry-action pulse-btn-sm pulse-icon-btn' : 'product-secondary pulse-btn-sm pulse-icon-btn'}
                        aria-expanded={isOpen}
                        onClick={() => void toggleExplain(item)}
                      >
                        <PulseIcon kind="spark" /> {isOpen ? copy.whyClose : copy.whyBtn}
                      </button>
                      <button
                        type="button"
                        className="product-secondary pulse-btn-sm pulse-icon-btn"
                        onClick={() => void loadStreamForTopic(item.topic, true)}
                      >
                        <PulseIcon kind="chat" /> {copy.commentsBtn}
                      </button>
                      <Link
                        className="entry-link pulse-360-link"
                        href={pulseUnified360Href(item.topic, item.wiki_article, region)}
                      >
                        {copy.open360}
                      </Link>
                    </div>

                    {isOpen && renderExplainPanel(item)}
                  </article>
                );
              })}
              </section>
            </>
          )}

          {/* Dedicated Live Anonymized Human Commentary Stream Panel */}
          <section
            ref={streamSectionRef}
            className="product-result-card pulse-stream-section"
            aria-labelledby="pulse-stream-heading"
            data-testid="pulse-stream-panel"
          >
            <div className="pulse-stream-head">
              <div>
                <h2 id="pulse-stream-heading">{copy.streamHeading}</h2>
                <p className="result-chart-note">{copy.streamSubtitle}</p>
              </div>
              {streamTopic && (
                <button
                  type="button"
                  className="entry-action"
                  disabled={streamBusy}
                  onClick={() => void loadStreamForTopic(streamTopic, false)}
                >
                  {streamBusy ? copy.streamLoading : `${copy.streamLoadBtn} · ${streamTopic}`}
                </button>
              )}
            </div>

            <div className="pulse-pill-row" role="tablist" aria-label={copy.streamHeading}>
              {topics.slice(0, 8).map(t => (
                <button
                  key={t.topic}
                  type="button"
                  role="tab"
                  aria-selected={streamTopic === t.topic}
                  className={streamTopic === t.topic ? 'history-pill is-active' : 'history-pill'}
                  onClick={() => void loadStreamForTopic(t.topic, false)}
                >
                  #{t.rank} {t.topic}
                </button>
              ))}
            </div>

            {streamBusy && (
              <p className="event-analyst-status" role="status">
                <span className="event-analyst-pulse" aria-hidden="true" />
                <span>{copy.streamLoading}</span>
              </p>
            )}

            {streamErr && <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[uiLocale], streamErr)}</p>}

            {!streamBusy && !streamErr && !activeStreamData && (
              <p className="entry-note">{copy.streamIdleHint}</p>
            )}

            {!streamBusy && activeStreamData && (
              <div className="pulse-stream-body">
                {activeStreamData.collective_summary && (
                  <div className="pulse-collective-card" data-testid="pulse-collective-summary">
                    <div className="pulse-collective-head">
                      <strong className="pulse-icon-label"><PulseIcon kind="chat" /> {copy.collectiveHeading}</strong>
                      {activeStreamData.collective_summary.ai_status === 'verified' && activeStreamData.collective_summary.model_used && (
                        <span className="pulse-ai-chip">{activeStreamData.collective_summary.model_used}</span>
                      )}
                    </div>
                    <h3 className="pulse-collective-headline">{activeStreamData.collective_summary.headline}</h3>
                    <p className="pulse-collective-summary">{activeStreamData.collective_summary.summary}</p>
                    {activeStreamData.collective_summary.key_tensions.length > 0 && (
                      <ul className="pulse-collective-tensions">
                        {activeStreamData.collective_summary.key_tensions.map((item, idx) => {
                          const part = splitLabeledBullet(item);
                          return (
                            <li key={idx}>
                              {part.label ? (
                                <>
                                  <strong className="brief-bullet-label">{part.label}:</strong> {part.body}
                                </>
                              ) : (
                                part.body
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                    <p className="pulse-caveat-note">ⓘ {activeStreamData.collective_summary.caveat}</p>
                  </div>
                )}

                <div className="pulse-stream-meta-row">
                  {activeStreamData.filtering_funnel && (
                    <span className="pulse-funnel-pill">
                      {fill(copy.streamFunnel, {
                        raw: String(activeStreamData.filtering_funnel.raw_fetched),
                        bots: String((activeStreamData.filtering_funnel.excluded_news_bots ?? 0) + (activeStreamData.filtering_funnel.excluded_neural_news ?? 0)),
                        human: String(activeStreamData.filtering_funnel.human_sample_n),
                      })}
                    </span>
                  )}
                  {(activeStreamData.hidden_low_quality_or_profane ?? activeStreamData.filtering_funnel?.hidden_low_quality_or_profane ?? 0) > 0 && (
                    <span className="pulse-shield-pill">
                      <PulseIcon kind="shield" /> {fill(copy.streamHiddenProfane, {
                        count: String(activeStreamData.hidden_low_quality_or_profane ?? activeStreamData.filtering_funnel?.hidden_low_quality_or_profane ?? 0),
                      })}
                    </span>
                  )}
                  {activeStreamData.nlp_telemetry && <NlpTelemetryBadge telemetry={activeStreamData.nlp_telemetry} />}
                </div>

                {activeStreamData.hissiyat_profile && activeStreamData.sample_size > 0 && (
                  <div className="pulse-mini-hissiyat">
                    {activeStreamData.hissiyat_profile.dimensions.map(dim => (
                      <div key={dim.id} className="pulse-mini-dim">
                        <div className="pulse-mini-dim-head">
                          <span>{dCopy.dimensions[dim.id as HissiyatDimensionId]?.label ?? dim.id}</span>
                          <strong>{dim.share_percent}% ({dim.count})</strong>
                        </div>
                        <div className="hissiyat-bar-track" aria-hidden="true">
                          <span
                            className={`hissiyat-bar-fill is-${dim.id}`}
                            style={{width: `${dim.share_percent > 0 ? Math.max(4, Math.min(100, dim.share_percent)) : 0}%`}}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {activeStreamData.excerpts.length === 0 ? (
                  <p className="entry-note pulse-sparse-note">
                    {activeStreamData.sample_size > 0 ? copy.sparseVoicesNote : copy.streamEmpty}
                  </p>
                ) : (
                  <div className="pulse-curated-block">
                    <div className="pulse-curated-head">
                      <h3 className="pulse-curated-heading">
                        {copy.curatedVoicesHeading} ({activeStreamData.excerpts.length})
                      </h3>
                      <ExcerptTranslateControl state={streamTranslation} uiLocale={uiLocale} />
                    </div>
                    {activeStreamData.sparse_curated_voices && (
                      <p className="entry-note pulse-sparse-note">{copy.sparseVoicesNote}</p>
                    )}
                    <ul className="discourse-excerpt-list pulse-stream-list">
                      {activeStreamData.excerpts.map((ex, idx) => {
                        const shown = streamTranslation.getText(idx, ex.excerpt);
                        return (
                          <li key={ex.id} className="discourse-excerpt-card">
                            <div className="discourse-excerpt-meta">
                              <span className="discourse-source-tag">{dCopy.sourceNames[ex.source] ?? ex.source}</span>
                              <span className="discourse-excerpt-date">{formatPulseShortDate(ex.published_at, uiLocale)}</span>
                              {ex.dimensions.map(dim => (
                                <span key={dim} className={`hissiyat-pill is-${dim}`}>
                                  {dCopy.dimensions[dim]?.label ?? dim}
                                </span>
                              ))}
                              {shown.isTranslated && (
                                <span className="excerpt-translated-tag">{streamTranslation.translatedTag}</span>
                              )}
                            </div>
                            <p className="discourse-excerpt-body">{shown.text}</p>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}

                <p className="pulse-caveat-note pulse-icon-label"><PulseIcon kind="lock" /> {copy.streamPrivacy}</p>
              </div>
            )}
          </section>

          {/* Sticky Multi-Compare Bottom Tray when 1..4 topics selected */}
          {selectedCompare.length > 0 && (
            <aside className="pulse-compare-tray no-print" aria-live="polite" data-testid="pulse-compare-tray">
              <div className="pulse-tray-chips">
                {selectedCompare.map(topic => (
                  <button
                    key={topic}
                    type="button"
                    className="pulse-tray-chip"
                    onClick={() => toggleCompareTopic(topic)}
                  >
                    {topic} ×
                  </button>
                ))}
              </div>
              <div className="pulse-tray-actions">
                {selectedCompare.length >= 2 ? (
                  <Link className="entry-action" href={pulseCompareTopicsHref(selectedCompare, region)}>
                    {fill(copy.compareTrayLabel, {count: String(selectedCompare.length)})}
                  </Link>
                ) : (
                  <span className="pulse-tray-hint">{copy.compareTrayHint}</span>
                )}
                <button type="button" className="product-secondary" onClick={() => setSelectedCompare([])}>
                  {copy.compareClear}
                </button>
              </div>
            </aside>
          )}
        </>
      )}
    </div>
  );
}
