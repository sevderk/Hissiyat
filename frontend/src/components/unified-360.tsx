'use client';

import {useEffect, useMemo, useRef, useState, type FormEvent} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {QUICK_PICK_TOPICS} from '@/lib/case-gallery';
import {
  allTrendsGeographies, featuredGeographies, formatTrendsGeography, liveTrendsCopy,
} from '@/lib/trends-live';
import {firstWikiDay, lastWikiDay, wikiCopy} from '@/lib/wiki-pageviews';
import {crossCopy} from '@/lib/cross-study';
import {formatPeakLagText} from '@/lib/event-analyst';
import {
  liveDiscourseCopy, type DiscourseBriefResponse, type DiscourseSourceId, type HissiyatDimensionId,
} from '@/lib/live-discourse';
import {splitLabeledBullet} from '@/lib/monthly-pulse';
import type {NlpEngineOption} from '@/lib/nlp-telemetry';
import type {JourneyScope} from '@/lib/research-journey-scope';
import {
  unified360Copy, type Unified360Result, type Unified360Scope, type Unified360Window,
} from '@/lib/unified-360';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Draft, type Run} from '@/lib/research-workspace';
import {EventAnalystPanel} from './event-analyst';
import {ExcerptTranslateControl, useExcerptTranslation} from './excerpt-translator';
import {useRegisterDiscourseBrief} from './export-toolbar';
import {CollectiveDiscourseCard, DiscourseFunnelBanner} from './live-discourse';
import {NlpEngineSelector, NlpTelemetryBadge} from './nlp-telemetry';
import {ResearchResultLayout} from './research-result-layout';
import {TrendPlot} from './trend-plot';
import {WikiEditBurstStrip} from './wiki-edit-burst';
import {RunGlobalAttentionPanel} from './world-map';

export type Unified360Prefill = {
  topic?: string;
  wiki_article?: string;
  language?: 'tr' | 'en';
  geo?: string;
  window?: '30d' | '60d' | '90d';
};

type Unified360Tab = 'overview' | 'events' | 'discourse' | 'geo';

const publicSources: DiscourseSourceId[] = ['bluesky', 'mastodon', 'lemmy', 'hackernews'];
const dimensionOrder: HissiyatDimensionId[] = ['need_question', 'positive_support', 'concern_critique', 'experience'];
const windowOptions: Unified360Window[] = ['30d', '60d', '90d', 'custom'];

function fill(template: string, values: Record<string, string>) {
  return template.replace(/\{([a-z]+)\}/g, (match, key: string) => values[key] ?? match);
}

function defaultCustomDates() {
  const end = lastWikiDay();
  const d = new Date(end + 'T00:00:00Z');
  d.setUTCDate(d.getUTCDate() - 29);
  return {start: d.toISOString().slice(0, 10), end};
}

export function Unified360Form({
  initial,
  journey,
  active = true,
  prefill,
}: {
  initial?: Draft;
  journey?: JourneyScope;
  active?: boolean;
  prefill?: Unified360Prefill;
}) {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = unified360Copy[uiLocale];
  const dCopy = liveDiscourseCopy[uiLocale];
  const router = useRouter();
  const saved = initial?.scope?.source === 'unified_360' ? initial.scope : null;
  const fallbackDates = defaultCustomDates();

  const [topic, setTopic] = useState(prefill?.topic ?? saved?.topic ?? journey?.term ?? journey?.article ?? '');
  const [language, setLanguage] = useState<'tr' | 'en'>(prefill?.language ?? saved?.language ?? journey?.edition ?? uiLocale);
  const [geo, setGeo] = useState(prefill?.geo ?? saved?.geo ?? journey?.geography ?? (uiLocale === 'tr' ? 'TR' : 'worldwide'));
  const [windowMode, setWindowMode] = useState<Unified360Window>(prefill?.window ?? saved?.window ?? '30d');
  const [start, setStart] = useState(saved?.start ?? journey?.start ?? fallbackDates.start);
  const [end, setEnd] = useState(saved?.end ?? journey?.end ?? fallbackDates.end);
  const [wikiArticle, setWikiArticle] = useState(prefill?.wiki_article ?? saved?.wiki_article ?? '');
  const [sources, setSources] = useState<DiscourseSourceId[]>(
    saved?.discourse_sources?.length ? saved.discourse_sources : [...publicSources],
  );
  const [nlpEngine, setNlpEngine] = useState<NlpEngineOption>(saved?.nlp_engine ?? 'auto');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (!active) return null;

  const geos = allTrendsGeographies.map(code => ({code, label: formatTrendsGeography(code, uiLocale)}));
  const featuredSet = new Set<string>(featuredGeographies);

  function toggleSource(id: DiscourseSourceId) {
    setError('');
    setSources(current => {
      if (current.includes(id)) {
        return current.length > 1 ? current.filter(item => item !== id) : current;
      }
      return [...current, id];
    });
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const cleanedTopic = topic.trim();
    if (cleanedTopic.length < 2) {
      setError('invalid_topic');
      return;
    }
    if (windowMode === 'custom' && (!start || !end || start >= end)) {
      setError('invalid_pageview_period');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const payload: Unified360Scope = {
        source: 'unified_360',
        topic: cleanedTopic,
        language,
        ui_locale: uiLocale,
        geo,
        window: windowMode,
        discourse_sources: sources,
        nlp_engine: nlpEngine,
        ...(windowMode === 'custom' ? {start, end} : {}),
        ...(wikiArticle.trim() ? {wiki_article: wikiArticle.trim()} : {}),
        ...(journey?.question.trim() ? {question: journey.question.trim()} : {}),
      };
      journey?.setTrends({term: cleanedTopic, geography: geo});
      const run = await workspaceRequest<Run>('runs/unified-360', {
        method: 'POST',
        data: payload,
        signal: AbortSignal.timeout(78000),
      });
      journey?.finishQuestion?.();
      router.push('/results/' + run.id);
    } catch (failure) {
      setError(failure instanceof WorkspaceError ? failure.message : 'invalid_input');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="unified-360-study" aria-labelledby="unified-360-heading">
      {prefill?.topic && (
        <p className="studio-prefill-banner" role="status">
          <strong>{prefill.topic}</strong> · {copy.prefillNote}
        </p>
      )}
      <form className="study-form studio-card-form" onSubmit={onSubmit} noValidate>
        <div className="studio-form-head">
          <h2 id="unified-360-heading">{copy.title}</h2>
          <p>{copy.intro}</p>
        </div>
        <fieldset disabled={busy}>
          <label htmlFor="u360-topic">{copy.topicLabel}</label>
          <input
            id="u360-topic"
            required
            minLength={2}
            maxLength={120}
            placeholder={copy.topicPlaceholder}
            value={topic}
            onChange={event => {setTopic(event.target.value); setError('');}}
          />
          <div className="quick-pick-row" role="group" aria-label={uiLocale === 'tr' ? 'Hızlı konu seçimi' : 'Quick-pick topics'}>
            {QUICK_PICK_TOPICS[language].map(chip => (
              <button
                key={chip}
                type="button"
                className={topic === chip ? 'quick-pick-chip is-active' : 'quick-pick-chip'}
                onClick={() => {setTopic(chip); setWikiArticle(''); setError('');}}
              >
                {chip}
              </button>
            ))}
          </div>

          <div className="study-months">
            <label htmlFor="u360-language">
              {copy.languageLabel}
              <select
                id="u360-language"
                value={language}
                onChange={event => setLanguage(event.target.value as 'tr' | 'en')}
              >
                <option value="tr">{dCopy.languages.tr}</option>
                <option value="en">{dCopy.languages.en}</option>
              </select>
            </label>
            <label htmlFor="u360-geo">
              {copy.geoLabel}
              <select
                id="u360-geo"
                value={geo}
                onChange={event => setGeo(event.target.value)}
              >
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
                <label htmlFor="u360-start">
                  {copy.startLabel}
                  <input
                    id="u360-start"
                    type="date"
                    min={firstWikiDay}
                    max={lastWikiDay()}
                    value={start}
                    onChange={event => {setStart(event.target.value); setError('');}}
                  />
                </label>
                <label htmlFor="u360-end">
                  {copy.endLabel}
                  <input
                    id="u360-end"
                    type="date"
                    min={firstWikiDay}
                    max={lastWikiDay()}
                    value={end}
                    onChange={event => {setEnd(event.target.value); setError('');}}
                  />
                </label>
              </div>
            )}
          </fieldset>

          <details className="product-disclosure u360-advanced" open={Boolean(prefill?.wiki_article)}>
            <summary>{copy.advancedToggle}</summary>
            <label htmlFor="u360-wiki-article">{copy.wikiOverrideLabel}</label>
            <input
              id="u360-wiki-article"
              maxLength={200}
              placeholder={copy.wikiOverridePlaceholder}
              value={wikiArticle}
              onChange={event => setWikiArticle(event.target.value)}
            />
            <fieldset className="discourse-source-checks">
              <legend>{dCopy.sourcesLabel}</legend>
              {publicSources.map(id => (
                <label key={id} className="study-consent discourse-source-option">
                  <input
                    type="checkbox"
                    checked={sources.includes(id)}
                    onChange={() => toggleSource(id)}
                  />
                  <span>
                    <strong>{dCopy.sources[id].label}</strong>
                    <small>{dCopy.sources[id].note}</small>
                  </span>
                </label>
              ))}
              <label className="study-consent discourse-source-option">
                <input
                  type="checkbox"
                  checked={sources.includes('wikimedia_talk')}
                  onChange={() => toggleSource('wikimedia_talk')}
                />
                <span>
                  <strong>{dCopy.sources.wikimedia_talk.label}</strong>
                  <small>{dCopy.editorialGroupHint}</small>
                </span>
              </label>
            </fieldset>
            <NlpEngineSelector
              id="u360-nlp-engine"
              value={nlpEngine}
              onChange={setNlpEngine}
              disabled={busy}
            />
          </details>

          <div className="studio-form-footer">
            <button id="u360-submit" className="entry-action" type="submit">{copy.run}</button>
            <span className="studio-privacy-hint">ⓘ {dCopy.privacyNotice}</span>
          </div>
        </fieldset>
        {busy && <p className="studio-running-status" role="status">{copy.running}</p>}
        {error && (
          <p className="study-error" role="alert">
            {Object.hasOwn(copy.errors, error)
              ? copy.errors[error as keyof typeof copy.errors]
              : workspaceMessage(workspaceCopy[uiLocale], error)}
          </p>
        )}
      </form>
    </section>
  );
}

export function Unified360ResultView({
  runId,
  scope,
  data,
}: {
  runId: string;
  scope: Unified360Scope;
  data: Unified360Result;
}) {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = unified360Copy[uiLocale];
  const dCopy = liveDiscourseCopy[uiLocale];
  const tCopy = liveTrendsCopy[uiLocale];
  const wCopy = wikiCopy[uiLocale];
  const cCopy = crossCopy[uiLocale];
  const registerDiscourseBrief = useRegisterDiscourseBrief();

  const number = new Intl.NumberFormat(uiLocale, {maximumFractionDigits: 1});
  const shortDate = new Intl.DateTimeFormat(uiLocale, {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const fullDate = new Intl.DateTimeFormat(uiLocale, {dateStyle: 'medium', timeZone: 'UTC'});
  const fmtShort = (value: string) => shortDate.format(new Date(value.includes('T') ? value : value + 'T00:00:00Z'));
  const fmtFull = (value: string) => fullDate.format(new Date(value.includes('T') ? value : value + 'T00:00:00Z'));

  const primaryPoints = data.wiki?.points ?? data.trends?.points ?? [];
  const defaultIdx = (() => {
    if (data.wiki?.summary.peak_day) {
      const idx = primaryPoints.findIndex(p => p.date === data.wiki?.summary.peak_day);
      if (idx >= 0) return idx;
    }
    if (data.trends?.summary.peak_period) {
      const idx = primaryPoints.findIndex(p => p.date === data.trends?.summary.peak_period);
      if (idx >= 0) return idx;
    }
    return Math.max(0, primaryPoints.length - 1);
  })();

  const [activeTab, setActiveTab] = useState<Unified360Tab>('overview');
  const [cursor, setActive] = useState<number>();
  const [trigger, setTrigger] = useState<{date: string; seriesLabel?: string; nonce: number} | null>(null);
  const [brief, setBrief] = useState<DiscourseBriefResponse | null>(null);
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefError, setBriefError] = useState<string | null>(null);
  const activeReq = useRef<AbortController | null>(null);

  useEffect(() => () => activeReq.current?.abort(), [runId]);

  const active = cursor ?? defaultIdx;
  const activePoint = primaryPoints[active] ?? primaryPoints[0];
  const activeDateIso = activePoint?.date ?? data.end;

  async function requestDiscourseBrief() {
    if (briefLoading) return;
    activeReq.current?.abort();
    const controller = new AbortController();
    activeReq.current = controller;
    setBriefLoading(true);
    setBriefError(null);
    try {
      const response = await workspaceRequest<DiscourseBriefResponse>(`runs/${runId}/discourse-brief`, {
        method: 'POST',
        data: {language: uiLocale},
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(52000)]),
      });
      if (!controller.signal.aborted) {
        setBrief(response);
        registerDiscourseBrief?.(response);
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setBriefError(failure instanceof WorkspaceError ? failure.message : 'gemini_unavailable');
      }
    } finally {
      if (!controller.signal.aborted) setBriefLoading(false);
    }
  }

  const geoLabel = formatTrendsGeography(data.geo, uiLocale);
  const u360ExcerptTexts = useMemo(
    () => (data.discourse?.excerpts ?? []).map(item => item.excerpt),
    [data.discourse],
  );
  const excerptTranslation = useExcerptTranslation({
    texts: u360ExcerptTexts,
    uiLocale,
    declaredLang: data.discourse?.language ?? data.language,
  });
  const allOk = data.sub_status.wiki.status === 'ok'
    && data.sub_status.trends.status === 'ok'
    && data.sub_status.discourse.status === 'ok';
  const question = scope.question || fill(copy.defaultQuestion, {topic: data.topic});
  const answer = allOk ? copy.headlineBoth : copy.headlinePartial;

  const alignedDaily = Boolean(data.wiki && data.trends && data.trends.cadence === 'daily'
    && data.trends.points.length === data.wiki.points.length);

  type AttentionChart = {
    key: string;
    title: string;
    subtitle: string;
    points: {date: string; value: number | null; status: 'observed' | 'missing' | 'suppressed'}[];
    unit: string;
    ticks: number[];
    isTrends: boolean;
    anomalies: typeof data.anomalies;
  };
  const charts: AttentionChart[] = [];
  if (data.wiki) {
    const wikiMax = Math.max(1, ...data.wiki.points.map(p => p.value ?? 0));
    const wikiStep = Math.max(1, Math.ceil(wikiMax / 4));
    charts.push({
      key: 'wiki',
      title: tCopy.wikiCross.wikiChart,
      subtitle: `${data.wiki.title} · ${wCopy.editions[data.wiki.edition]}${data.wiki_auto_resolved ? ` · ${copy.autoResolvedNote}` : ''}`,
      points: data.wiki.points,
      unit: cCopy.viewUnit,
      ticks: [4, 3, 2, 1, 0].map(v => v * wikiStep),
      isTrends: false,
      anomalies: (data.anomalies ?? []).filter(a => a.series_label.startsWith('Wikipedia:')),
    });
  }
  if (data.trends) {
    const trendsMax = Math.max(1, ...data.trends.points.map(p => p.value ?? 0));
    const trendsStep = Math.max(1, Math.ceil(trendsMax / 4));
    charts.push({
      key: 'trends',
      title: tCopy.wikiCross.trendsChart,
      subtitle: `${data.trends.term} · ${geoLabel} · ${tCopy.cadences[data.trends.cadence]}`,
      points: data.trends.points,
      unit: tCopy.indexUnit,
      ticks: [4, 3, 2, 1, 0].map(v => v * trendsStep),
      isTrends: true,
      anomalies: (data.anomalies ?? []).filter(a => a.series_label.startsWith('Google Trends:')),
    });
  }

  const {kpis} = data;
  const peakAttentionValue = kpis.peak_attention.wiki
    ? `${number.format(kpis.peak_attention.wiki.value)} ${cCopy.viewUnit}`
    : kpis.peak_attention.trends
      ? `${number.format(kpis.peak_attention.trends.value)} ${tCopy.indexUnit}`
      : copy.kpis.noData;
  const peakAttentionNote = [
    kpis.peak_attention.wiki ? `Wiki: ${fmtShort(kpis.peak_attention.wiki.date)}` : null,
    kpis.peak_attention.trends
      ? `Trends: ${number.format(kpis.peak_attention.trends.value)} (${fmtShort(kpis.peak_attention.trends.date)})`
      : null,
  ].filter(Boolean).join(' · ') || '—';

  const editKpiValue = kpis.edit_bursts
    ? `${number.format(kpis.edit_bursts.total_edits)} ${copy.kpis.editsUnit}`
    : copy.kpis.noData;
  const editKpiNote = kpis.edit_bursts?.peak_day
    ? `${fmtShort(kpis.edit_bursts.peak_day)} · ${number.format(kpis.edit_bursts.peak_edits)} (${number.format(kpis.edit_bursts.peak_ratio)}×)`
    : '—';

  const lagKpiValue = kpis.peak_lag
    ? (kpis.peak_lag.abs_lag_days === 0
      ? copy.kpis.simultaneous
      : `${kpis.peak_lag.abs_lag_days} ${uiLocale === 'tr' ? 'gün' : 'd'}`)
    : fill(copy.kpis.anomaliesCount, {count: String(kpis.anomaly_count)});
  const lagKpiNote = kpis.peak_lag
    ? formatPeakLagText(kpis.peak_lag, uiLocale)
    : fill(copy.kpis.anomaliesCount, {count: String(kpis.anomaly_count)});

  const dominantLabel = kpis.dominant_hissiyat
    ? (kpis.dominant_hissiyat.id === 'neutral_informational'
      ? copy.kpis.neutralLabel
      : dCopy.dimensions[kpis.dominant_hissiyat.id].label)
    : copy.kpis.noData;
  const dominantNote = kpis.dominant_hissiyat
    ? `${number.format(kpis.dominant_hissiyat.share_percent)}% (${kpis.dominant_hissiyat.count}/${kpis.discourse_sample})`
    : '—';

  const discourse = data.discourse;
  const dimensionsById = new Map((discourse?.hissiyat_profile.dimensions ?? []).map(d => [d.id, d]));
  const neutralCount = discourse
    ? (discourse.hissiyat_profile.neutral_informational_count ?? discourse.hissiyat_profile.unclassified_count)
    : 0;
  const neutralPct = discourse
    ? (discourse.hissiyat_profile.neutral_informational_percent
      ?? (discourse.hissiyat_profile.total_analyzed > 0
        ? Math.round((neutralCount / discourse.hissiyat_profile.total_analyzed) * 1000) / 10
        : 0))
    : 0;
  const editorialExcerpts = discourse?.editorial_excerpts ?? [];
  const anomalyCount = data.anomalies?.length ?? 0;

  return (
    <ResearchResultLayout
      className="measured-result unified-360-result"
      lead={{
        id: 'unified-360-result',
        questionAsHeading: true,
        badge: copy.badge,
        question,
        answer,
        scope: `${fmtFull(data.start)} – ${fmtFull(data.end)} · ${dCopy.languages[data.language]} · ${geoLabel}`,
      }}
      measurementNote={<p>{copy.caveat}</p>}
      next={
        <>
          <p>{copy.nextPrompt}</p>
          <Link className="entry-link" href="/research?preset=unified-360">{copy.nextLink}</Link>
        </>
      }
      details={
        <>
          <ul className="discourse-status-list">
            {(['wiki', 'trends', 'discourse'] as const).map(src => (
              <li key={src}>
                <strong>{copy.sourceLabels[src]}</strong>: {copy.subStatusLabels[data.sub_status[src].status]}
                {data.sub_status[src].error ? ` (${data.sub_status[src].error})` : ''}
              </li>
            ))}
          </ul>
          {data.wiki && (
            <p>
              <a className="entry-link" href={data.wiki.article_url} target="_blank" rel="noreferrer">
                {data.wiki.title}
              </a> · {wCopy.editions[data.wiki.edition]}
            </p>
          )}
          {discourse?.talk_page?.page_url && (
            <p>
              <a className="entry-link" href={discourse.talk_page.page_url} target="_blank" rel="noreferrer">
                {dCopy.talkPageLink}{discourse.talk_page.talk_title ? ` (${discourse.talk_page.talk_title})` : ''}
              </a>
            </p>
          )}
          <p>{dCopy.privacyNotice}</p>
        </>
      }
    >
      {/* Compact Source Status Pills */}
      <ul className="u360-source-pills" aria-label={uiLocale === 'tr' ? 'Kaynak durumları' : 'Source statuses'}>
        {(['wiki', 'trends', 'discourse'] as const).map(src => {
          const st = data.sub_status[src].status;
          return (
            <li key={src} className={`u360-source-pill is-${st}`}>
              <span>{copy.sourceLabels[src]}</span>
              <strong>{copy.subStatusLabels[st]}</strong>
            </li>
          );
        })}
      </ul>

      {/* Executive Top KPI Strip */}
      <dl className="unified-kpi-strip" data-testid="unified-360-kpis">
        <div className="unified-kpi-card">
          <dt>{copy.kpis.peakAttention}</dt>
          <dd>{peakAttentionValue}</dd>
          <span className="unified-kpi-note">{peakAttentionNote}</span>
        </div>
        <div className="unified-kpi-card">
          <dt>{copy.kpis.editBursts}</dt>
          <dd>{editKpiValue}</dd>
          <span className="unified-kpi-note">{editKpiNote}</span>
        </div>
        <div className="unified-kpi-card">
          <dt>{copy.kpis.peakLag}</dt>
          <dd>{lagKpiValue}</dd>
          <span className="unified-kpi-note">{lagKpiNote}</span>
        </div>
        <div className="unified-kpi-card">
          <dt>{copy.kpis.discourseSample}</dt>
          <dd>{kpis.discourse_sample > 0 ? `N = ${number.format(kpis.discourse_sample)}` : copy.kpis.noData}</dd>
          <span className="unified-kpi-note">
            {discourse?.sources_active?.length
              ? discourse.sources_active.map(s => dCopy.sourceNames[s] ?? s).join(', ')
              : '—'}
          </span>
        </div>
        <div className="unified-kpi-card">
          <dt>{copy.kpis.dominantHissiyat}</dt>
          <dd>{dominantLabel}</dd>
          <span className="unified-kpi-note">{dominantNote}</span>
        </div>
      </dl>

      {/* Anti-Overwhelm Interactive Studio Tabs */}
      <div className="u360-tablist no-print" role="tablist" aria-label={copy.badge} data-testid="u360-tablist">
        <button
          id="u360-tab-overview"
          type="button"
          role="tab"
          aria-selected={activeTab === 'overview'}
          aria-controls="u360-panel-overview"
          className={`u360-tab-btn ${activeTab === 'overview' ? 'is-active' : ''}`}
          onClick={() => setActiveTab('overview')}
        >
          <span>{copy.tabs.overview}</span>
          <span className="u360-tab-badge">{charts.length}</span>
        </button>
        <button
          id="u360-tab-events"
          type="button"
          role="tab"
          aria-selected={activeTab === 'events'}
          aria-controls="u360-panel-events"
          className={`u360-tab-btn ${activeTab === 'events' ? 'is-active' : ''}`}
          onClick={() => setActiveTab('events')}
        >
          <span>{copy.tabs.events}</span>
          <span className={`u360-tab-badge ${anomalyCount > 0 ? 'is-signal' : ''}`}>
            {anomalyCount > 0
              ? fill(copy.tabs.spikesBadge, {count: String(anomalyCount)})
              : copy.tabs.readyBadge}
          </span>
        </button>
        <button
          id="u360-tab-discourse"
          type="button"
          role="tab"
          aria-selected={activeTab === 'discourse'}
          aria-controls="u360-panel-discourse"
          className={`u360-tab-btn ${activeTab === 'discourse' ? 'is-active' : ''}`}
          onClick={() => setActiveTab('discourse')}
        >
          <span>{copy.tabs.discourse}</span>
          <span className="u360-tab-badge is-teal">N={kpis.discourse_sample}</span>
        </button>
        <button
          id="u360-tab-geo"
          type="button"
          role="tab"
          aria-selected={activeTab === 'geo'}
          aria-controls="u360-panel-geo"
          className={`u360-tab-btn ${activeTab === 'geo' ? 'is-active' : ''}`}
          onClick={() => setActiveTab('geo')}
        >
          <span>{copy.tabs.geo}</span>
          <span className="u360-tab-badge">{copy.tabs.geoBadge}</span>
        </button>
      </div>

      {/* TAB 1 — OVERVIEW & CHARTS */}
      <section
        id="u360-panel-overview"
        role="tabpanel"
        aria-labelledby="u360-tab-overview"
        className="u360-section u360-tab-panel"
        hidden={activeTab !== 'overview'}
      >
        <header className="u360-section-head print-only-head">
          <h2>{copy.sectionA.title}</h2>
        </header>

        {data.sub_status.trends.status === 'not_configured' && (
          <p className="entry-note">{copy.sectionA.trendsNotConfigured}</p>
        )}
        {data.sub_status.trends.status === 'unavailable' && (
          <p className="entry-note">{copy.sectionA.trendsUnavailable}</p>
        )}
        {(data.sub_status.wiki.status === 'no_article' || data.sub_status.wiki.status === 'not_found') && (
          <p className="entry-note">{copy.sectionA.wikiNotFound}</p>
        )}
        {data.sub_status.wiki.status === 'unavailable' && (
          <p className="entry-note">{copy.sectionA.wikiUnavailable}</p>
        )}

        {charts.length === 0 ? (
          <div className="product-result-card study-panel">
            <p>{copy.sectionA.unavailable}</p>
          </div>
        ) : (
          <>
            {anomalyCount > 0 && (
              <p className="u360-tab-hint no-print">ⓘ {copy.tabs.investigateHint}</p>
            )}
            {primaryPoints.length > 1 && (
              <label className="no-print studio-slider-label" htmlFor="u360-day-slider">
                <span>{wCopy.selectDay} · <strong>{fmtFull(activeDateIso)}</strong></span>
                <input
                  id="u360-day-slider"
                  type="range"
                  min={0}
                  max={primaryPoints.length - 1}
                  value={Math.min(active, primaryPoints.length - 1)}
                  aria-valuetext={fmtFull(activeDateIso)}
                  onChange={event => setActive(event.target.valueAsNumber)}
                />
              </label>
            )}

            {charts.map(chart => {
              const chartIdx = chart.points.length === primaryPoints.length
                ? Math.min(active, chart.points.length - 1)
                : Math.max(0, chart.points.findIndex(p => p.date.slice(0, 10) === activeDateIso.slice(0, 10)));
              const selectedPt = chart.points[chartIdx] ?? chart.points[0];
              return (
                <figure className="product-result-card t1-result-chart" key={chart.key}>
                  <figcaption>{chart.title}</figcaption>
                  <p className="result-chart-note">{chart.subtitle}</p>
                  <TrendPlot
                    points={chart.points}
                    activeIndex={charts.length === 1 || alignedDaily ? Math.min(active, chart.points.length - 1) : undefined}
                    onSelect={charts.length === 1 || alignedDaily ? setActive : undefined}
                    anomalies={chart.anomalies}
                    onAnomalyClick={anomaly => {
                      const idx = primaryPoints.findIndex(p => p.date.slice(0, 10) === anomaly.date.slice(0, 10));
                      if (idx >= 0) setActive(idx);
                      setActiveTab('events');
                      setTrigger(prev => ({date: anomaly.date, seriesLabel: anomaly.series_label, nonce: (prev?.nonce ?? 0) + 1}));
                    }}
                    ticks={chart.ticks}
                    chartLabel={chart.title}
                    formatDate={fmtShort}
                    formatValue={number.format}
                  />
                  {selectedPt && (
                    <p className="result-chart-selection" role="status">
                      {fmtFull(selectedPt.date)} · {selectedPt.value === null
                        ? tCopy.missing
                        : chart.isTrends && selectedPt.value === 0
                          ? tCopy.ambiguousZero
                          : `${number.format(selectedPt.value)} ${chart.unit}`}
                    </p>
                  )}
                </figure>
              );
            })}

            {data.wiki?.edit_activity && (
              <WikiEditBurstStrip
                activity={data.wiki.edit_activity}
                articleTitle={data.wiki.title}
                activeDate={activeDateIso}
                onSelectDate={iso => {
                  const idx = primaryPoints.findIndex(p => p.date.slice(0, 10) === iso);
                  if (idx >= 0) setActive(idx);
                }}
              />
            )}
          </>
        )}
      </section>

      {/* TAB 2 — AI EVENT DETECTIVE */}
      <section
        id="u360-panel-events"
        role="tabpanel"
        aria-labelledby="u360-tab-events"
        className="u360-section u360-tab-panel"
        hidden={activeTab !== 'events'}
      >
        <header className="u360-section-head print-only-head">
          <h2>{copy.tabs.events}</h2>
        </header>
        {charts.length === 0 ? (
          <div className="product-result-card study-panel">
            <p>{copy.sectionA.unavailable}</p>
          </div>
        ) : (
          <EventAnalystPanel
            runId={runId}
            activeDate={activeDateIso}
            onSelectDate={iso => {
              const idx = primaryPoints.findIndex(p => p.date.slice(0, 10) === iso);
              if (idx >= 0) setActive(idx);
            }}
            anomalies={data.anomalies}
            divergences={data.divergences}
            peakLag={data.peak_lag}
            triggerDate={trigger}
          />
        )}
      </section>

      {/* TAB 3 — LIVE PUBLIC HISSIYAT & DISCOURSE */}
      <section
        id="u360-panel-discourse"
        role="tabpanel"
        aria-labelledby="u360-tab-discourse"
        className="u360-section u360-tab-panel"
        hidden={activeTab !== 'discourse'}
      >
        <header className="u360-section-head print-only-head">
          <h2>{copy.sectionB.title}</h2>
        </header>

        {discourse && (
          <DiscourseFunnelBanner
            funnel={discourse.filtering_funnel}
            lowHumanSample={discourse.low_human_sample}
            hiddenProfane={discourse.hidden_low_quality_or_profane}
          />
        )}

        {!discourse || discourse.sample_size === 0 ? (
          <div className="product-result-card study-panel">
            <p>{data.sub_status.discourse.status === 'unavailable' ? copy.sectionB.unavailable : copy.sectionB.empty}</p>
          </div>
        ) : (
          <>
            <CollectiveDiscourseCard summary={discourse.collective_summary} />

            <section className="product-result-card hissiyat-profile-card" aria-labelledby="u360-hissiyat-heading">
              <header className="hissiyat-card-head">
                <h3 id="u360-hissiyat-heading">{dCopy.profileTitle}</h3>
                <p className="result-chart-note">{dCopy.profileNote}</p>
                <NlpTelemetryBadge telemetry={discourse.nlp_telemetry} />
              </header>
              <ul className="hissiyat-bars">
                {dimensionOrder.map(dimId => {
                  const dim = dimensionsById.get(dimId) ?? {id: dimId, count: 0, share_percent: 0};
                  const meta = dCopy.dimensions[dimId];
                  const barWidth = dim.count > 0 ? Math.max(4, Math.min(100, dim.share_percent)) : 0;
                  return (
                    <li key={dimId} className={`hissiyat-bar-row is-${dimId}`}>
                      <div className="hissiyat-bar-label">
                        <strong>{meta.label}</strong>
                        <span className="hissiyat-bar-stat">
                          {number.format(dim.count)} / {number.format(discourse.hissiyat_profile.total_analyzed)} ({number.format(dim.share_percent)}%)
                        </span>
                      </div>
                      <div className="hissiyat-bar-track" aria-hidden="true">
                        <span className={`hissiyat-bar-fill is-${dimId}`} style={{width: `${barWidth}%`}} />
                      </div>
                      <p className="hissiyat-bar-note">{meta.note}</p>
                    </li>
                  );
                })}
                {neutralCount > 0 && (
                  <li className="hissiyat-bar-row is-neutral">
                    <div className="hissiyat-bar-label">
                      <strong>{dCopy.neutralLabel}</strong>
                      <span className="hissiyat-bar-stat">
                        {number.format(neutralCount)} / {number.format(discourse.hissiyat_profile.total_analyzed)} ({number.format(neutralPct)}%)
                      </span>
                    </div>
                    <div className="hissiyat-bar-track" aria-hidden="true">
                      <span className="hissiyat-bar-fill" style={{width: `${Math.max(4, Math.min(100, neutralPct))}%`}} />
                    </div>
                    <p className="hissiyat-bar-note">{dCopy.neutralNote}</p>
                  </li>
                )}
              </ul>
            </section>

            <section className="product-result-card hissiyat-themes-card" aria-labelledby="u360-themes-heading">
              <h3 id="u360-themes-heading">{dCopy.themesTitle}</h3>
              {discourse.themes.length === 0 ? (
                <p className="result-chart-note">{dCopy.themesEmpty}</p>
              ) : (
                <div className="theme-cards">
                  {discourse.themes.map(theme => (
                    <article key={theme.id} className="theme-card">
                      <div className="theme-card-head">
                        <h4>{theme.label}</h4>
                        <span className="theme-card-size">
                          {fill(dCopy.postCount, {count: number.format(theme.size)})} · {number.format(theme.share_percent)}%
                        </span>
                      </div>
                      {theme.keywords.length > 0 && (
                        <ul className="theme-keyword-pills">
                          {theme.keywords.map(word => <li key={word}>{word}</li>)}
                        </ul>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </section>

            <section className="product-result-card event-analyst" aria-labelledby="u360-discourse-ai-heading">
              <div className="event-analyst-header">
                <div>
                  <h3 id="u360-discourse-ai-heading">{dCopy.aiTitle}</h3>
                  <p className="event-analyst-subtitle">{dCopy.aiSubtitle}</p>
                </div>
                {brief?.model_used && (
                  <span className="event-analyst-model-badge">
                    {brief.model_used}
                    {brief.timing_ms ? ` · ${(brief.timing_ms.total_ms / 1000).toFixed(1)}s` : ''}
                  </span>
                )}
              </div>
              <div className="event-analyst-actions no-print">
                <button
                  type="button"
                  className="entry-action"
                  disabled={briefLoading}
                  onClick={() => void requestDiscourseBrief()}
                >
                  {briefLoading ? dCopy.aiRunning : dCopy.aiButton}
                </button>
              </div>
              {briefError && <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[uiLocale], briefError)}</p>}
              {brief?.ai_status === 'key_missing' && <p className="entry-note">{dCopy.aiKeyMissing}</p>}
              {brief?.ai_status === 'insufficient_sample' && <p className="entry-note">{dCopy.aiInsufficient}</p>}
              {brief?.ai_status === 'provider_error' && (
                <p className="study-error" role="alert">
                  {workspaceMessage(workspaceCopy[uiLocale], brief.ai_error?.code ?? 'gemini_unavailable')}
                  {brief.ai_error?.detail ? ` (${brief.ai_error.detail})` : ''}
                </p>
              )}
              {brief?.brief && (
                <div className="event-analyst-output">
                  <h4 className="event-analyst-headline">{brief.brief.headline}</h4>
                  <p className="event-analyst-summary">{brief.brief.summary}</p>
                  {brief.brief.dominant_themes.length > 0 && (
                    <ul className="discourse-brief-themes">
                      {brief.brief.dominant_themes.map((item, idx) => {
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
                  {brief.brief.caveat && <p className="event-analyst-uncertainty">{brief.brief.caveat}</p>}
                </div>
              )}
            </section>

            <details className="product-disclosure no-print">
              <summary>{fill(dCopy.excerptsTitle, {count: number.format(discourse.excerpts.length)})}</summary>
              <div className="excerpt-section-bar">
                <p className="result-chart-note">{dCopy.excerptsPrivacy}</p>
                {!discourse.excerpts_stripped_on_save && (
                  <ExcerptTranslateControl state={excerptTranslation} uiLocale={uiLocale} />
                )}
              </div>
              {!discourse.excerpts_stripped_on_save && discourse.sparse_curated_voices && (
                <p className="entry-note">{dCopy.sparseVoicesNote}</p>
              )}
              {discourse.excerpts_stripped_on_save ? (
                <div className="entry-note">
                  <strong>{dCopy.excerptsStrippedTitle}</strong>
                  <p>{dCopy.excerptsStrippedBody}</p>
                </div>
              ) : discourse.excerpts.length === 0 ? (
                <p className="result-chart-note">{dCopy.emptyBody}</p>
              ) : (
                <ul className="discourse-excerpts">
                  {discourse.excerpts.map((item, idx) => {
                    const shown = excerptTranslation.getText(idx, item.excerpt);
                    return (
                      <li key={item.id} className="discourse-excerpt-card">
                        <div className="discourse-excerpt-meta">
                          <span className="discourse-source-tag">{dCopy.sourceNames[item.source] ?? item.source}</span>
                          {item.dimensions.map(dim => (
                            <span key={dim} className={`hissiyat-pill is-${dim}`}>
                              {dCopy.dimensions[dim].label}
                            </span>
                          ))}
                          {shown.isTranslated && (
                            <span className="excerpt-translated-tag">{excerptTranslation.translatedTag}</span>
                          )}
                        </div>
                        <p>{shown.text}</p>
                      </li>
                    );
                  })}
                </ul>
              )}
            </details>

            {editorialExcerpts.length > 0 && (
              <details className="product-disclosure no-print">
                <summary>{fill(dCopy.editorialExcerptsTitle, {count: number.format(editorialExcerpts.length)})}</summary>
                <p className="result-chart-note">{dCopy.editorialSeparatedNote}</p>
                <ul className="discourse-excerpts">
                  {editorialExcerpts.map(item => (
                    <li key={item.id} className="discourse-excerpt-card">
                      <div className="discourse-excerpt-meta">
                        <span className="discourse-source-tag">{dCopy.sourceNames[item.source] ?? item.source}</span>
                      </div>
                      <p>{item.excerpt}</p>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </>
        )}
      </section>

      {/* TAB 4 — GLOBAL ATTENTION MAP (Lazy-loaded on demand, preserved for print) */}
      <section
        id="u360-panel-geo"
        role="tabpanel"
        aria-labelledby="u360-tab-geo"
        className="u360-section u360-tab-panel"
        hidden={activeTab !== 'geo'}
      >
        <header className="u360-section-head print-only-head">
          <h2>{copy.tabs.geo}</h2>
        </header>
        <RunGlobalAttentionPanel
          runId={runId}
          active={activeTab === 'geo'}
          fallback={{
            topic: data.topic || scope.topic,
            wiki_article: data.wiki?.title ?? scope.wiki_article ?? null,
            language: scope.language,
            start: data.start,
            end: data.end,
          }}
        />
      </section>
    </ResearchResultLayout>
  );
}
