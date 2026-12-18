'use client';

import {useMemo, useRef, useState, type FormEvent} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {
  COMPARE_SLOTS,
  COMPARE_SLOT_COLORS,
  comparePresetChips,
  liveCompareCopy,
  pointValueForSlot,
  resolveCompareSides,
  type AlignedDualPoint,
  type CompareBriefResponse,
  type ComparePresetChip,
  type CompareSideEntry,
  type CompareSlot,
  type LiveComparePrefill,
  type LiveCompareResult,
  type LiveCompareScope,
} from '@/lib/live-compare';
import {splitLabeledBullet} from '@/lib/monthly-pulse';
import {liveDiscourseCopy, type HissiyatDimensionId} from '@/lib/live-discourse';
import {type NlpEngineOption} from '@/lib/nlp-telemetry';
import type {JourneyScope} from '@/lib/research-journey-scope';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Run} from '@/lib/research-workspace';
import {allTrendsGeographies, featuredGeographies, formatTrendsGeography} from '@/lib/trends-live';
import {type Unified360Window} from '@/lib/unified-360';
import {firstWikiDay, lastWikiDay} from '@/lib/wiki-pageviews';
import {NlpTelemetryBadge, NlpEngineSelector} from './nlp-telemetry';
import {ExcerptTranslateControl, useExcerptTranslation} from './excerpt-translator';
import {useRegisterDiscourseBrief} from './export-toolbar';
import {CollectiveDiscourseCard} from './live-discourse';

function fill(template: string, values: Record<string, string>) {
  return template.replace(/\{([a-zA-Z]+)\}/g, (match, key: string) => values[key] ?? match);
}

function defaultCompareRange(days: number): {start: string; end: string} {
  const endStr = lastWikiDay();
  const endDate = new Date(`${endStr}T00:00:00Z`);
  const startDate = new Date(endDate.getTime() - (days - 1) * 86_400_000);
  const startStr = startDate.toISOString().slice(0, 10);
  return {start: startStr < firstWikiDay ? firstWikiDay : startStr, end: endStr};
}

function slotColor(slot: CompareSlot): string {
  return COMPARE_SLOT_COLORS[slot] ?? '#0ea5e9';
}

function MultiAttentionChart({
  sides,
  trends,
  wiki,
  locale,
}: {
  sides: CompareSideEntry[];
  trends: AlignedDualPoint[];
  wiki: AlignedDualPoint[];
  locale: 'tr' | 'en';
}) {
  const copy = liveCompareCopy[locale];
  const slots = sides.map(s => s.slot);
  const hasTrends = trends.some(p => slots.some(slot => pointValueForSlot(p, slot) !== null));
  const hasWiki = wiki.some(p => slots.some(slot => pointValueForSlot(p, slot) !== null));
  const [mode, setMode] = useState<'trends' | 'wiki'>(hasTrends ? 'trends' : 'wiki');
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const activeSeries = mode === 'trends' ? trends : wiki;
  const numFmt = new Intl.NumberFormat(locale, {maximumFractionDigits: 1});
  const shortFmt = new Intl.DateTimeFormat(locale, {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const fmtDay = (iso: string) => {
    try {
      return shortFmt.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
    } catch {
      return iso;
    }
  };

  const chart = useMemo(() => {
    const W = 760;
    const H = 260;
    const padL = 58;
    const padR = 20;
    const padT = 18;
    const padB = 34;
    const innerW = W - padL - padR;
    const innerH = H - padT - padB;
    const vals: number[] = [];
    for (const p of activeSeries) {
      for (const side of sides) {
        const v = pointValueForSlot(p, side.slot);
        if (typeof v === 'number') vals.push(v);
      }
    }
    const maxVal = vals.length ? Math.max(...vals, 1) : 1;
    const xAt = (idx: number) => padL + (activeSeries.length <= 1 ? innerW / 2 : (idx / (activeSeries.length - 1)) * innerW);
    const yAt = (v: number) => padT + innerH - (v / maxVal) * innerH;

    const paths = sides.map(side => {
      let d = '';
      let open = false;
      activeSeries.forEach((pt, idx) => {
        const val = pointValueForSlot(pt, side.slot);
        if (typeof val !== 'number') {
          open = false;
          return;
        }
        const x = xAt(idx).toFixed(1);
        const y = yAt(val).toFixed(1);
        d += open ? ` L${x},${y}` : ` M${x},${y}`;
        open = true;
      });
      return {slot: side.slot, color: slotColor(side.slot), d: d.trim()};
    });

    const yTicks = [0, 0.5, 1].map(frac => ({
      val: Math.round(maxVal * frac),
      y: padT + innerH - frac * innerH,
    }));

    const xTickIdxs = activeSeries.length <= 1
      ? [0]
      : Array.from(new Set([
        0,
        Math.floor((activeSeries.length - 1) / 3),
        Math.floor(((activeSeries.length - 1) * 2) / 3),
        activeSeries.length - 1,
      ]));

    return {W, H, padL, padR, padT, padB, innerW, innerH, maxVal, xAt, yAt, paths, yTicks, xTickIdxs};
  }, [activeSeries, sides]);

  const hovered = hoverIdx !== null && hoverIdx >= 0 && hoverIdx < activeSeries.length ? activeSeries[hoverIdx] : null;

  return (
    <section className="product-result-card cmp-chart-card" aria-labelledby="cmp-chart-heading" data-testid="compare-dual-chart">
      <div className="cmp-chart-head">
        <div>
          <h2 id="cmp-chart-heading">{copy.dualChartHeading}</h2>
          <p className="result-chart-note">{copy.hoverHint}</p>
        </div>
        <div className="cmp-chart-toggle" role="tablist" aria-label={copy.dualChartHeading}>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'trends'}
            className={mode === 'trends' ? 'history-pill is-active' : 'history-pill'}
            disabled={!hasTrends}
            onClick={() => {setMode('trends'); setHoverIdx(null);}}
          >
            {copy.trendsTab}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'wiki'}
            className={mode === 'wiki' ? 'history-pill is-active' : 'history-pill'}
            disabled={!hasWiki}
            onClick={() => {setMode('wiki'); setHoverIdx(null);}}
          >
            {copy.wikiTab}
          </button>
        </div>
      </div>

      <div className="cmp-legend-row">
        {sides.map(side => (
          <span key={side.slot} className="cmp-legend-item">
            <i className="obs-dot" style={{background: slotColor(side.slot)}} aria-hidden="true" />
            <strong>{side.slot}:</strong> {side.topic}
          </span>
        ))}
        {hovered && (
          <span className="cmp-hover-readout" data-testid="compare-chart-tooltip">
            <strong>{fmtDay(hovered.date)}</strong>
            {sides.map(side => {
              const val = pointValueForSlot(hovered, side.slot);
              return (
                <span key={side.slot}>
                  · <strong style={{color: slotColor(side.slot)}}>{side.slot}:</strong>{' '}
                  <strong>{val != null ? numFmt.format(val) : '—'}</strong>
                </span>
              );
            })}
          </span>
        )}
      </div>

      {activeSeries.length === 0 ? (
        <p className="entry-note">{copy.chartNoData}</p>
      ) : (
        <div className="cmp-svg-wrap">
          <svg
            viewBox={`0 0 ${chart.W} ${chart.H}`}
            className="cmp-dual-svg"
            role="img"
            aria-label={sides.map(s => s.topic).join(' vs ')}
            onMouseLeave={() => setHoverIdx(null)}
          >
            {chart.yTicks.map(t => (
              <g key={t.val}>
                <line x1={chart.padL} y1={t.y} x2={chart.W - chart.padR} y2={t.y} className="cmp-grid-line" />
                <text x={chart.padL - 8} y={t.y + 4} textAnchor="end" className="cmp-axis-text">
                  {numFmt.format(t.val)}
                </text>
              </g>
            ))}

            {chart.paths.map(line => line.d ? (
              <path
                key={line.slot}
                d={line.d}
                fill="none"
                stroke={line.color}
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            ) : null)}

            {hovered && hoverIdx !== null && (
              <g>
                <line
                  x1={chart.xAt(hoverIdx)}
                  y1={chart.padT}
                  x2={chart.xAt(hoverIdx)}
                  y2={chart.H - chart.padB}
                  className="cmp-crosshair"
                />
                {sides.map(side => {
                  const val = pointValueForSlot(hovered, side.slot);
                  if (typeof val !== 'number') return null;
                  return (
                    <circle
                      key={side.slot}
                      cx={chart.xAt(hoverIdx)}
                      cy={chart.yAt(val)}
                      r="4.6"
                      fill={slotColor(side.slot)}
                      stroke="#0B1120"
                      strokeWidth="1.5"
                    />
                  );
                })}
              </g>
            )}

            {chart.xTickIdxs.map(idx => (
              <text key={idx} x={chart.xAt(idx)} y={chart.H - 10} textAnchor="middle" className="cmp-axis-text">
                {fmtDay(activeSeries[idx].date)}
              </text>
            ))}

            {activeSeries.map((pt, idx) => {
              const step = activeSeries.length <= 1 ? chart.innerW : chart.innerW / (activeSeries.length - 1);
              const rx = Math.max(chart.padL, chart.xAt(idx) - step / 2);
              const rw = Math.max(8, step);
              return (
                <rect
                  key={pt.date}
                  x={rx}
                  y={chart.padT}
                  width={rw}
                  height={chart.innerH}
                  fill="transparent"
                  onMouseEnter={() => setHoverIdx(idx)}
                  onFocus={() => setHoverIdx(idx)}
                />
              );
            })}
          </svg>
        </div>
      )}
    </section>
  );
}

function initialTopicList(prefill?: LiveComparePrefill): string[] {
  if (prefill?.topics && prefill.topics.length >= 2) {
    return prefill.topics.slice(0, 4);
  }
  return [prefill?.topic_a ?? '', prefill?.topic_b ?? ''];
}

function initialWikiList(prefill: LiveComparePrefill | undefined, count: number): string[] {
  const base = prefill?.wiki_articles?.length
    ? prefill.wiki_articles.map(w => w ?? '')
    : [prefill?.wiki_article_a ?? '', prefill?.wiki_article_b ?? ''];
  while (base.length < count) base.push('');
  return base.slice(0, count);
}

export function LiveCompareForm({
  journey,
  active = true,
  prefill,
}: {
  journey?: JourneyScope;
  active?: boolean;
  prefill?: LiveComparePrefill;
}) {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = liveCompareCopy[uiLocale];
  const dCopy = liveDiscourseCopy[uiLocale];
  const router = useRouter();
  const presets = useMemo(() => comparePresetChips(uiLocale), [uiLocale]);

  const initTopics = initialTopicList(prefill);
  const [topics, setTopics] = useState<string[]>(initTopics);
  const [wikis, setWikis] = useState<string[]>(initialWikiList(prefill, initTopics.length));
  const [language, setLanguage] = useState<'tr' | 'en'>(prefill?.language ?? uiLocale);
  const [geo, setGeo] = useState(prefill?.geo ?? (prefill?.language === 'tr' ? 'TR' : uiLocale === 'tr' ? 'TR' : 'worldwide'));
  const [windowMode, setWindowMode] = useState<Unified360Window>(prefill?.window ?? '30d');
  const defaults = defaultCompareRange(30);
  const [start, setStart] = useState(defaults.start);
  const [end, setEnd] = useState(defaults.end);
  const [nlpEngine, setNlpEngine] = useState<NlpEngineOption>('auto');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const running = useRef<AbortController | null>(null);

  const featuredSet = new Set<string>(featuredGeographies);
  const geos = useMemo(
    () => allTrendsGeographies.map(code => ({code, label: formatTrendsGeography(code, uiLocale)})),
    [uiLocale],
  );

  function applyPreset(chip: ComparePresetChip) {
    const nextTopics = chip.topics.slice(0, 4);
    const nextWikis = nextTopics.map((_, idx) => chip.wiki_articles?.[idx] ?? '');
    setTopics(nextTopics);
    setWikis(nextWikis);
    setLanguage(chip.language);
    setGeo(chip.geo);
    setWindowMode(chip.window);
    setError('');
  }

  function updateTopic(index: number, value: string) {
    setTopics(prev => prev.map((item, i) => (i === index ? value : item)));
    setError('');
  }

  function updateWiki(index: number, value: string) {
    setWikis(prev => prev.map((item, i) => (i === index ? value : item)));
  }

  function addTopicSlot() {
    if (topics.length >= 4) return;
    setTopics(prev => [...prev, '']);
    setWikis(prev => [...prev, '']);
    setError('');
  }

  function removeTopicSlot(index: number) {
    if (topics.length <= 2 || index < 2) return;
    setTopics(prev => prev.filter((_, i) => i !== index));
    setWikis(prev => prev.filter((_, i) => i !== index));
    setError('');
  }

  function swapFirstTwo() {
    setTopics(prev => (prev.length >= 2 ? [prev[1], prev[0], ...prev.slice(2)] : prev));
    setWikis(prev => (prev.length >= 2 ? [prev[1], prev[0], ...prev.slice(2)] : prev));
    setError('');
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (running.current || !active) return;
    const cleaned = topics.map(t => t.normalize('NFC').trim());
    if (cleaned.length < 2 || cleaned.some(t => t.length < 2)) {
      setError('invalid_topic');
      return;
    }
    const lowered = cleaned.map(t => t.replace(/İ/g, 'i').replace(/I/g, 'ı').toLowerCase());
    if (new Set(lowered).size !== lowered.length) {
      setError('distinct_topics_required');
      return;
    }
    setBusy(true);
    setError('');
    const controller = new AbortController();
    running.current = controller;
    try {
      const cleanedWikis = wikis.slice(0, cleaned.length).map(w => {
        const s = w.trim();
        return s || null;
      });
      const payload: Record<string, unknown> = {
        source: 'compare_live',
        topics: cleaned,
        topic_a: cleaned[0],
        topic_b: cleaned[1],
        language,
        ui_locale: uiLocale,
        geo,
        window: windowMode,
        nlp_engine: nlpEngine,
        discourse_sources: ['bluesky', 'mastodon', 'lemmy', 'hackernews'],
      };
      if (cleanedWikis.some(Boolean)) {
        payload.wiki_articles = cleanedWikis;
        if (cleanedWikis[0]) payload.wiki_article_a = cleanedWikis[0];
        if (cleanedWikis[1]) payload.wiki_article_b = cleanedWikis[1];
      }
      if (windowMode === 'custom') {
        payload.start = start;
        payload.end = end;
      }
      if (journey?.question.trim()) {
        payload.question = journey.question.trim();
      }
      const run = await workspaceRequest<Run>('runs/compare-live', {
        method: 'POST',
        data: payload,
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(125000)]),
      });
      journey?.finishQuestion?.();
      router.push('/results/' + run.id);
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure instanceof WorkspaceError ? failure.message : 'backend_unavailable');
      }
    } finally {
      running.current = null;
      setBusy(false);
    }
  }

  const windowOptions: Unified360Window[] = ['30d', '60d', '90d', 'custom'];

  return (
    <section className="unified-360-shell" aria-labelledby="compare-live-heading" data-testid="compare-live-form">
      <div className="study-form unified-360-form">
        <div className="unified-360-banner">
          <span className="entry-badge is-compare">{copy.badge}</span>
          <h2 id="compare-live-heading">{copy.title}</h2>
          <p>{copy.subtitle}</p>
        </div>

        <div className="quick-pick-block" role="group" aria-label={copy.presetsLabel}>
          <span className="quick-pick-label">{copy.presetsLabel}:</span>
          <div className="quick-pick-row">
            {presets.map(chip => (
              <button
                key={chip.id}
                type="button"
                className="quick-pick-chip"
                onClick={() => applyPreset(chip)}
              >
                {chip.label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={submit}>
          <div className={`cmp-multi-inputs count-${topics.length}`}>
            {topics.map((val, idx) => {
              const slot = COMPARE_SLOTS[idx];
              const slotKey = slot.toLowerCase();
              return (
                <div key={slot} className={`cmp-input-col is-${slotKey}`}>
                  <div className="cmp-input-label-row">
                    <label htmlFor={`cmp-topic-${slotKey}`}>
                      <span className={`cmp-col-dot is-${slotKey}`} aria-hidden="true" />{' '}
                      {fill(copy.topicSlot, {slot})}
                    </label>
                    {idx >= 2 && (
                      <button
                        type="button"
                        className="cmp-remove-topic-btn"
                        aria-label={`${copy.removeTopic} (${slot})`}
                        title={copy.removeTopic}
                        onClick={() => removeTopicSlot(idx)}
                      >
                        ×
                      </button>
                    )}
                  </div>
                  <input
                    id={`cmp-topic-${slotKey}`}
                    required
                    minLength={2}
                    maxLength={120}
                    placeholder={copy.placeholders[idx] ?? copy.placeholders[0]}
                    value={val}
                    onChange={e => updateTopic(idx, e.target.value)}
                  />
                </div>
              );
            })}
          </div>

          <div className="cmp-topic-controls">
            {topics.length < 4 && (
              <button
                type="button"
                className="product-secondary cmp-add-topic-btn"
                onClick={addTopicSlot}
              >
                {copy.addTopic}
              </button>
            )}
            <button
              type="button"
              className="product-secondary cmp-swap-inline-btn"
              onClick={swapFirstTwo}
            >
              ⇄ {copy.swap}
            </button>
          </div>

          <div className="study-months">
            <label htmlFor="cmp-language">
              {copy.languageLabel}
              <select
                id="cmp-language"
                value={language}
                onChange={e => {
                  const next = e.target.value as 'tr' | 'en';
                  setLanguage(next);
                  if (geo === 'TR' && next === 'en') setGeo('worldwide');
                  if (geo === 'worldwide' && next === 'tr') setGeo('TR');
                }}
              >
                <option value="tr">{dCopy.languages.tr}</option>
                <option value="en">{dCopy.languages.en}</option>
              </select>
            </label>

            <label htmlFor="cmp-geo">
              {copy.geoLabel}
              <select id="cmp-geo" value={geo} onChange={e => setGeo(e.target.value)}>
                <optgroup label={uiLocale === 'tr' ? 'Öne çıkanlar' : 'Featured'}>
                  {geos.filter(g => featuredSet.has(g.code)).map(g => (
                    <option key={g.code} value={g.code}>{g.label}</option>
                  ))}
                </optgroup>
                <optgroup label={uiLocale === 'tr' ? 'Diğer bölgeler' : 'Other regions'}>
                  {geos.filter(g => !featuredSet.has(g.code)).map(g => (
                    <option key={g.code} value={g.code}>{g.label}</option>
                  ))}
                </optgroup>
              </select>
            </label>
          </div>

          <fieldset className="u360-window-group">
            <legend>{copy.windowLabel}</legend>
            <div className="product-actions" role="group" aria-label={copy.windowLabel}>
              {windowOptions.map(opt => (
                <button
                  key={opt}
                  type="button"
                  className={windowMode === opt ? 'entry-action' : 'product-secondary'}
                  aria-pressed={windowMode === opt}
                  onClick={() => {setWindowMode(opt); setError('');}}
                >
                  {copy.windows[opt]}
                </button>
              ))}
            </div>
            {windowMode === 'custom' && (
              <div className="study-months">
                <label>
                  {uiLocale === 'tr' ? 'Başlangıç' : 'Start'}
                  <input type="date" min={firstWikiDay} max={lastWikiDay()} value={start} onChange={e => setStart(e.target.value)} />
                </label>
                <label>
                  {uiLocale === 'tr' ? 'Bitiş' : 'End'}
                  <input type="date" min={firstWikiDay} max={lastWikiDay()} value={end} onChange={e => setEnd(e.target.value)} />
                </label>
              </div>
            )}
          </fieldset>

          <details className="product-disclosure">
            <summary>{copy.advancedSummary}</summary>
            <div className="study-months">
              {topics.map((_, idx) => {
                const slot = COMPARE_SLOTS[idx];
                const slotKey = slot.toLowerCase();
                return (
                  <label key={slot} htmlFor={`cmp-wiki-${slotKey}`}>
                    {fill(copy.wikiSlot, {slot})}
                    <input
                      id={`cmp-wiki-${slotKey}`}
                      maxLength={200}
                      value={wikis[idx] ?? ''}
                      onChange={e => updateWiki(idx, e.target.value)}
                    />
                  </label>
                );
              })}
            </div>
            <NlpEngineSelector id="cmp-nlp-engine" value={nlpEngine} onChange={setNlpEngine} disabled={busy} />
          </details>

          {error && (
            <p className="study-error" role="alert">
              {error === 'distinct_topics_required'
                ? copy.errorDistinct
                : error === 'invalid_topic'
                  ? copy.errorTopic
                  : workspaceMessage(workspaceCopy[uiLocale], error)}
            </p>
          )}

          <div className="product-actions">
            <button type="submit" className="entry-action" disabled={busy}>
              {busy ? fill(copy.running, {count: String(topics.length)}) : fill(copy.submit, {count: String(topics.length)})}
            </button>
          </div>
          {busy && (
            <p className="event-analyst-status" role="status">
              <span className="event-analyst-pulse" aria-hidden="true" />
              <span>{fill(copy.running, {count: String(topics.length)})}</span>
            </p>
          )}
        </form>
      </div>
    </section>
  );
}

function CompareSideExcerptsList({
  side,
  studyLanguage,
  uiLocale,
  emptyLabel,
  fmtDay,
}: {
  side: CompareSideEntry;
  studyLanguage: 'tr' | 'en';
  uiLocale: 'tr' | 'en';
  emptyLabel: string;
  fmtDay: (iso: string) => string;
}) {
  const dCopy = liveDiscourseCopy[uiLocale];
  const texts = useMemo(() => side.excerpts.map(ex => ex.excerpt), [side.excerpts]);
  const translation = useExcerptTranslation({
    texts,
    uiLocale,
    declaredLang: studyLanguage,
  });

  if (side.excerpts.length === 0) {
    return (
      <>
        <CollectiveDiscourseCard summary={side.collective_summary} compact />
        <p className="result-chart-note">{emptyLabel}</p>
      </>
    );
  }

  return (
    <>
      <CollectiveDiscourseCard summary={side.collective_summary} compact />
      {side.sparse_curated_voices && (
        <p className="entry-note">{dCopy.sparseVoicesNote}</p>
      )}
      <ExcerptTranslateControl state={translation} uiLocale={uiLocale} />
      <ul className="discourse-excerpt-list cmp-excerpt-scroll">
        {side.excerpts.map((ex, idx) => {
          const shown = translation.getText(idx, ex.excerpt);
          return (
            <li key={ex.id} className="discourse-excerpt-card">
              <div className="discourse-excerpt-meta">
                <span className="discourse-source-tag">{dCopy.sourceNames[ex.source] ?? ex.source}</span>
                <span className="discourse-excerpt-date">{fmtDay(ex.published_at)}</span>
                {ex.dimensions.map(dim => (
                  <span key={dim} className={`hissiyat-pill is-${dim}`}>
                    {dCopy.dimensions[dim]?.label ?? dim}
                  </span>
                ))}
                {shown.isTranslated && (
                  <span className="excerpt-translated-tag">{translation.translatedTag}</span>
                )}
              </div>
              <p className="discourse-excerpt-body">{shown.text}</p>
            </li>
          );
        })}
      </ul>
    </>
  );
}

export function LiveCompareResultView({
  runId,
  scope,
  data,
}: {
  runId: string;
  scope: LiveCompareScope;
  data: LiveCompareResult;
}) {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = liveCompareCopy[uiLocale];
  const dCopy = liveDiscourseCopy[uiLocale];
  const registerDiscourseBrief = useRegisterDiscourseBrief();

  const sides = useMemo(() => resolveCompareSides(data), [data]);
  const [excerptSlot, setExcerptSlot] = useState<CompareSlot>('A');
  const [briefRes, setBriefRes] = useState<CompareBriefResponse | null>(null);
  const [briefBusy, setBriefBusy] = useState(false);
  const [briefErr, setBriefErr] = useState<string | null>(null);

  const numFmt = new Intl.NumberFormat(uiLocale, {maximumFractionDigits: 1});
  const intFmt = new Intl.NumberFormat(uiLocale, {maximumFractionDigits: 0});
  const shortDateFmt = new Intl.DateTimeFormat(uiLocale, {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const fmtDay = (iso: string | null | undefined) => {
    if (!iso) return '—';
    try {
      return shortDateFmt.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
    } catch {
      return iso;
    }
  };

  async function runCompareBrief() {
    if (briefBusy) return;
    setBriefBusy(true);
    setBriefErr(null);
    try {
      const res = await workspaceRequest<CompareBriefResponse>(`runs/${runId}/compare-brief`, {
        method: 'POST',
        data: {language: uiLocale},
        signal: AbortSignal.timeout(50000),
      });
      setBriefRes(res);
      if (res.brief) {
        const totalSample = sides.reduce((acc, s) => acc + (s.kpi.discourse_sample || 0), 0);
        registerDiscourseBrief?.({
          mode: 'discourse_brief',
          language: res.language,
          sample_size: totalSample,
          sources_active: [],
          ai_status: 'verified',
          model_used: res.model_used,
          ai_error: null,
          brief: {
            headline: res.brief.headline,
            summary: res.brief.summary,
            dominant_themes: res.brief.contrast_bullets,
            caveat: res.brief.caveat,
          },
        });
      }
    } catch (failure) {
      setBriefErr(failure instanceof WorkspaceError ? failure.message : 'backend_unavailable');
    } finally {
      setBriefBusy(false);
    }
  }

  const nlpTel = sides.map(s => s.nlp_telemetry ?? s.kpi.nlp_telemetry).find(Boolean) ?? null;
  const stripped = Boolean(data.excerpts_stripped_on_save || sides.some(s => s.excerpts_stripped_on_save));
  const activeExcerptSide = sides.find(s => s.slot === excerptSlot) ?? sides[0];

  const dimLabel = (id: string) => {
    if (id === 'neutral_informational') return copy.neutralLabel;
    return dCopy.dimensions[id as HissiyatDimensionId]?.label ?? id;
  };

  const uniqueForSide = (side: CompareSideEntry) => {
    if (data.theme_diff.unique_by_slot?.[side.slot]) {
      return data.theme_diff.unique_by_slot[side.slot] ?? [];
    }
    if (side.slot === 'A') return data.theme_diff.unique_a_themes;
    if (side.slot === 'B') return data.theme_diff.unique_b_themes;
    return [];
  };

  return (
    <div className="cmp-result-shell" data-testid="compare-live-result">
      {/* Top Multi-Topic Hero Bar */}
      <header className="product-result-card cmp-hero-card">
        <div className="cmp-hero-top">
          <span className="entry-badge is-compare">{copy.badge}</span>
          <span className="cmp-scope-meta">
            {data.language.toUpperCase()} · {formatTrendsGeography(data.geo, uiLocale)} · {data.start} – {data.end}
          </span>
        </div>

        <div className={`cmp-hero-grid count-${sides.length}`}>
          {sides.map(side => {
            const slotKey = side.slot.toLowerCase();
            return (
              <div key={side.slot} className={`cmp-hero-side is-${slotKey}`}>
                <span className={`cmp-side-tag is-${slotKey}`}>{side.slot}</span>
                <div>
                  <h1>{side.topic}</h1>
                  {side.child_run_id && (
                    <Link className="entry-link cmp-drill-link" href={`/results/${side.child_run_id}`}>
                      {copy.open360}
                    </Link>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {scope.question && <p className="cmp-question-line">{scope.question}</p>}

        {nlpTel && (
          <div className="cmp-nlp-row">
            <NlpTelemetryBadge telemetry={nlpTel} />
          </div>
        )}
      </header>

      {/* Interactive 2–4 Line SVG Attention Chart */}
      <MultiAttentionChart
        sides={sides}
        trends={data.aligned_series.trends}
        wiki={data.aligned_series.wiki}
        locale={uiLocale}
      />

      {/* Responsive 2–4 Column KPI Matrix */}
      <section className="product-result-card cmp-kpi-section" aria-labelledby="cmp-kpi-heading">
        <h2 id="cmp-kpi-heading">{copy.kpiHeading}</h2>
        <div className="compare-table-wrap">
          <table className="compare-table cmp-matrix-table">
            <thead>
              <tr>
                <th scope="col" aria-label={copy.kpiHeading} />
                {sides.map(side => (
                  <th key={side.slot} scope="col">
                    <span className={`cmp-col-dot is-${side.slot.toLowerCase()}`} aria-hidden="true" /> {side.topic}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">{copy.kpiWikiPeak}</th>
                {sides.map(s => (
                  <td key={s.slot}>
                    {s.kpi.wiki_peak ? `${intFmt.format(s.kpi.wiki_peak.value)} ${copy.viewsUnit} (${fmtDay(s.kpi.wiki_peak.date)})` : '—'}
                  </td>
                ))}
              </tr>
              <tr>
                <th scope="row">{copy.kpiWikiTotal}</th>
                {sides.map(s => (
                  <td key={s.slot}>
                    {s.kpi.wiki_peak ? `${intFmt.format(s.kpi.wiki_peak.total)} ${copy.viewsUnit}` : '—'}
                  </td>
                ))}
              </tr>
              <tr>
                <th scope="row">{copy.kpiTrendsPeak}</th>
                {sides.map(s => (
                  <td key={s.slot}>
                    {s.kpi.trends_peak ? `${numFmt.format(s.kpi.trends_peak.value)} (${fmtDay(s.kpi.trends_peak.date)})` : '—'}
                  </td>
                ))}
              </tr>
              <tr>
                <th scope="row">{copy.kpiEdits}</th>
                {sides.map(s => (
                  <td key={s.slot}>
                    {s.kpi.wiki_edits ? `${intFmt.format(s.kpi.wiki_edits.total_edits)} ${copy.editsUnit}` : '—'}
                  </td>
                ))}
              </tr>
              <tr>
                <th scope="row">{copy.kpiPeaks}</th>
                {sides.map(s => (
                  <td key={s.slot}>{intFmt.format(s.kpi.merged_anomaly_dates)}</td>
                ))}
              </tr>
              <tr>
                <th scope="row">{copy.kpiSample}</th>
                {sides.map(s => (
                  <td key={s.slot}>N = {intFmt.format(s.kpi.discourse_sample)}</td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* 4-Dimension Hissiyat Multi-Topic Face-Off */}
      <section className="product-result-card cmp-hissiyat-section" aria-labelledby="cmp-hissiyat-heading" data-testid="compare-hissiyat-faceoff">
        <h2 id="cmp-hissiyat-heading">{copy.hissiyatHeading}</h2>
        <p className="result-chart-note">{copy.hissiyatSub}</p>
        <div className="cmp-faceoff-list">
          {data.hissiyat_diff.map(row => {
            const leaderSlot = row.leader_slot ?? (row.leader === 'a' ? 'A' : row.leader === 'b' ? 'B' : 'tie');
            const spreadVal = row.spread ?? Math.abs(row.delta_pct);
            const leaderSide = leaderSlot !== 'tie' ? sides.find(s => s.slot === leaderSlot) : null;
            const leadBadge = leaderSide
              ? fill(copy.leadSlot, {slot: leaderSide.topic, spread: numFmt.format(spreadVal)})
              : copy.leadTie;
            const badgeClass = leaderSlot === 'tie' ? 'is-tie' : `is-${leaderSlot.toLowerCase()}`;

            return (
              <div key={row.id} className="cmp-faceoff-row">
                <div className="cmp-faceoff-top">
                  <strong>{dimLabel(row.id)}</strong>
                  <span className={`cmp-delta-pill ${badgeClass}`}>{leadBadge}</span>
                </div>
                <div className={`cmp-faceoff-bars count-${sides.length}`}>
                  {sides.map(side => {
                    const cell = row.by_slot?.[side.slot]
                      ?? (side.slot === 'A' ? {pct: row.pct_a, count: row.count_a} : {pct: row.pct_b, count: row.count_b});
                    const slotKey = side.slot.toLowerCase();
                    return (
                      <div key={side.slot} className="cmp-bar-pair">
                        <div className="cmp-bar-meta">
                          <span>
                            <i className="obs-dot" style={{background: slotColor(side.slot)}} aria-hidden="true" />{' '}
                            {side.topic}
                          </span>
                          <strong>{numFmt.format(cell.pct)}% ({cell.count})</strong>
                        </div>
                        <div className="hissiyat-bar-track" aria-hidden="true">
                          <span
                            className={`hissiyat-bar-fill cmp-fill-${slotKey}`}
                            style={{width: `${cell.pct > 0 ? Math.max(3, Math.min(100, cell.pct)) : 0}%`}}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Ingredient-Diff Theme Comparison Board */}
      <section className="product-result-card cmp-themes-section" aria-labelledby="cmp-themes-heading" data-testid="compare-theme-board">
        <h2 id="cmp-themes-heading">{copy.themesHeading}</h2>
        <p className="result-chart-note">{copy.themesSub}</p>

        {/* Highlighted Shared Themes Strip */}
        <div className="cmp-theme-col is-shared cmp-shared-strip">
          <h3>{copy.sharedCenter}</h3>
          {data.theme_diff.shared_themes.length > 0 ? (
            <ul className="cmp-theme-pills">
              {data.theme_diff.shared_themes.map(t => {
                const slotTags = t.slots?.length ? t.slots.join(' · ') : `${t.support_a} · ${t.support_b}`;
                return (
                  <li key={t.term} className="cmp-theme-pill is-shared">
                    <span>{t.term}</span>
                    <small>{slotTags}</small>
                  </li>
                );
              })}
            </ul>
          ) : <p className="result-chart-note">{copy.noThemes}</p>}
        </div>

        {/* Responsive 2–4 Unique Theme Columns */}
        <div className={`cmp-unique-grid count-${sides.length}`}>
          {sides.map(side => {
            const items = uniqueForSide(side);
            const slotKey = side.slot.toLowerCase();
            return (
              <div key={side.slot} className={`cmp-theme-col is-${slotKey}`}>
                <h3>
                  <span className={`cmp-col-dot is-${slotKey}`} aria-hidden="true" />{' '}
                  {fill(copy.onlySide, {topic: side.topic})}
                </h3>
                {items.length > 0 ? (
                  <ul className="cmp-theme-pills">
                    {items.map(t => (
                      <li key={t.term} className={`cmp-theme-pill is-${slotKey}`}>
                        <span>{t.term}</span>
                        <small>{t.support}</small>
                      </li>
                    ))}
                  </ul>
                ) : <p className="result-chart-note">{copy.noThemes}</p>}
              </div>
            );
          })}
        </div>
      </section>

      {/* AI Comparative Brief (Gemini) */}
      <section className="product-result-card cmp-brief-section" aria-labelledby="cmp-brief-heading">
        <div className="cmp-brief-head">
          <div>
            <h2 id="cmp-brief-heading">{copy.briefHeading}</h2>
            <p className="result-chart-note">{copy.briefSub}</p>
          </div>
          <button
            type="button"
            className="entry-action no-print"
            disabled={briefBusy}
            onClick={() => void runCompareBrief()}
          >
            {briefBusy ? copy.briefLoading : copy.briefBtn}
          </button>
        </div>

        {briefErr && <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[uiLocale], briefErr)}</p>}
        {briefRes?.ai_status === 'key_missing' && <p className="entry-note">{copy.briefKeyMissing}</p>}
        {briefRes?.ai_status === 'provider_error' && (
          <p className="study-error" role="alert">{briefRes.ai_error?.detail || copy.briefKeyMissing}</p>
        )}
        {briefRes?.brief && (
          <div className="cmp-brief-body">
            <h3>{briefRes.brief.headline}</h3>
            <p>{briefRes.brief.summary}</p>
            {briefRes.brief.contrast_bullets.length > 0 && (
              <ul className="cmp-brief-bullets">
                {briefRes.brief.contrast_bullets.map((b, i) => {
                  const part = splitLabeledBullet(b);
                  return (
                    <li key={i}>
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
            <p className="result-chart-note">{briefRes.brief.caveat}</p>
          </div>
        )}
      </section>

      {/* RAM-Only Anonymized Excerpts (Side-by-side for 2 topics, topic-switcher tabs for 3–4 topics, ZERO AI provenance pills) */}
      <section className="product-result-card cmp-excerpts-section" aria-labelledby="cmp-excerpts-heading">
        <h2 id="cmp-excerpts-heading">{copy.excerptsHeading}</h2>
        {stripped ? (
          <p className="entry-note">{copy.excerptsStripped}</p>
        ) : sides.length <= 2 ? (
          <div className="cmp-excerpts-split">
            {sides.map(side => (
              <div key={side.slot} className="cmp-excerpts-col">
                <h3>
                  <span className={`cmp-col-dot is-${side.slot.toLowerCase()}`} aria-hidden="true" />{' '}
                  {fill(copy.excerptsCol, {topic: side.topic})} ({side.excerpts.length})
                </h3>
                <CompareSideExcerptsList
                  side={side}
                  studyLanguage={data.language}
                  uiLocale={uiLocale}
                  emptyLabel={copy.excerptsEmpty}
                  fmtDay={fmtDay}
                />
              </div>
            ))}
          </div>
        ) : (
          <div className="cmp-excerpts-tabbed">
            <div className="history-kind-pills cmp-excerpt-tabs" role="tablist" aria-label={copy.excerptsHeading}>
              {sides.map(side => (
                <button
                  key={side.slot}
                  type="button"
                  role="tab"
                  aria-selected={activeExcerptSide.slot === side.slot}
                  className={activeExcerptSide.slot === side.slot ? 'history-pill is-active' : 'history-pill'}
                  onClick={() => setExcerptSlot(side.slot)}
                >
                  <span className={`cmp-col-dot is-${side.slot.toLowerCase()}`} aria-hidden="true" />{' '}
                  {side.topic} <span className="pill-count">{side.excerpts.length}</span>
                </button>
              ))}
            </div>
            <CompareSideExcerptsList
              key={activeExcerptSide.slot}
              side={activeExcerptSide}
              studyLanguage={data.language}
              uiLocale={uiLocale}
              emptyLabel={copy.excerptsEmpty}
              fmtDay={fmtDay}
            />
          </div>
        )}
      </section>

      <div className="product-actions no-print">
        <Link className="product-secondary" href="/research?preset=compare">
          {copy.newCompare}
        </Link>
      </div>
    </div>
  );
}
