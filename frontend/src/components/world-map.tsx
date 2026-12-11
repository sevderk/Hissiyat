'use client';

import {useEffect, useRef, useState, type FormEvent} from 'react';
import {useLocale} from 'next-intl';
import {
  GEO_MAP_CLIENT_TIMEOUT_MS,
  WORLD_COUNTRIES,
  WORLD_VIEWBOX,
  choroplethFill,
  countryLabel,
  createGeoMapLoader,
  geoMapCopy,
  type GeoMapCountryCell,
  type GeoMapFallbackParams,
  type GeoMapPanelState,
  type GlobalAttentionResponse,
} from '@/lib/world-geo';
import {QUICK_PICK_TOPICS} from '@/lib/case-gallery';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError} from '@/lib/research-workspace';
import {useRegisterGeoMap} from './export-toolbar';

function fill(template: string, values: Record<string, string>) {
  return template.replace(/\{([a-z]+)\}/g, (m, k: string) => values[k] ?? m);
}

export function GlobalAttentionMapView({
  data,
}: {
  data: GlobalAttentionResponse;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = geoMapCopy[locale];
  const numFmt = new Intl.NumberFormat(locale, {maximumFractionDigits: 1});
  const intFmt = new Intl.NumberFormat(locale, {maximumFractionDigits: 0});

  const trendsReady = data.trends.status === 'ok' && data.trends.countries_active > 0;
  const wikiReady = data.wikipedia.status === 'ok' && data.wikipedia.editions_active > 0;

  const [layer, setLayer] = useState<'trends' | 'wikipedia'>(
    data.default_layer === 'trends' && trendsReady ? 'trends' : (wikiReady ? 'wikipedia' : 'trends'),
  );
  const [hoveredCode, setHoveredCode] = useState<string | null>(null);

  const activeMap: Record<string, GeoMapCountryCell> = layer === 'trends'
    ? data.trends.country_map
    : data.wikipedia.country_map;
  const activeSpread = layer === 'trends' ? data.trends.spread : data.wikipedia.spread;
  const activeNote = layer === 'trends'
    ? (locale === 'tr' ? data.trends.note_tr : data.trends.note_en)
    : (locale === 'tr' ? data.wikipedia.note_tr : data.wikipedia.note_en);

  const hoveredCell = hoveredCode ? activeMap[hoveredCode] : undefined;
  const topList = layer === 'trends'
    ? data.trends.items.slice(0, 10).map(item => ({
      key: item.country,
      country: item.country,
      label: countryLabel(item.country, locale),
      valueText: `${numFmt.format(item.mean_score)} ${copy.scoreUnit}`,
      share: item.share_percent,
      intensity: item.intensity,
      peakDay: item.peak_day,
      rank: item.rank,
      url: null as string | null,
    }))
    : data.wikipedia.items.slice(0, 10).map(item => ({
      key: `${item.edition}:${item.country}`,
      country: item.country,
      label: locale === 'tr' ? item.label_tr : item.label_en,
      valueText: `${intFmt.format(item.total_views)} ${copy.viewsUnit}`,
      share: item.share_percent,
      intensity: item.intensity,
      peakDay: item.peak_day,
      rank: item.rank,
      url: item.article_url,
    }));

  const topItem = topList[0];
  const contrast = data.insights.cross_layer_contrast;

  if (!trendsReady && !wikiReady) {
    return (
      <div className="product-result-card study-panel">
        <p>{copy.empty}</p>
      </div>
    );
  }

  return (
    <div className="world-map-shell" data-testid="global-attention-map">
      {/* Layer Toggle Bar */}
      <div className="world-map-header">
        <div className="world-layer-toggle" role="group" aria-label={copy.title}>
          <button
            type="button"
            className={`world-layer-btn ${layer === 'trends' ? 'is-active' : ''}`}
            disabled={!trendsReady}
            aria-pressed={layer === 'trends'}
            onClick={() => {setLayer('trends'); setHoveredCode(null);}}
          >
            <span>{copy.trendsLayer}</span>
            <span className="world-layer-pill">
              {trendsReady ? data.trends.countries_active : copy.trendsInactive}
            </span>
          </button>
          <button
            type="button"
            className={`world-layer-btn ${layer === 'wikipedia' ? 'is-active' : ''}`}
            disabled={!wikiReady}
            aria-pressed={layer === 'wikipedia'}
            onClick={() => {setLayer('wikipedia'); setHoveredCode(null);}}
          >
            <span>{copy.wikiLayer}</span>
            <span className="world-layer-pill">{data.wikipedia.editions_active}</span>
          </button>
        </div>
        <span className="world-map-window">{data.start} – {data.end}</span>
      </div>

      {/* 3 Compact Geo Insight Tiles */}
      <dl className="world-insight-strip">
        <div className="world-insight-tile">
          <dt>{copy.spreadTitle}</dt>
          <dd>{numFmt.format(activeSpread.index)} / 100</dd>
          <span>
            {copy.spreadLabels[activeSpread.label]} · {fill(copy.top3Note, {pct: numFmt.format(activeSpread.top3_share_percent)})}
          </span>
        </div>
        <div className="world-insight-tile">
          <dt>{copy.topRegionTitle}</dt>
          <dd>{topItem ? topItem.label : '—'}</dd>
          <span>{topItem ? `${topItem.valueText} (${numFmt.format(topItem.share)}%)` : '—'}</span>
        </div>
        <div className="world-insight-tile">
          <dt>{copy.contrastTitle}</dt>
          <dd>
            {contrast?.search_led
              ? `${copy.searchLed}: ${countryLabel(contrast.search_led.country, locale)}`
              : '—'}
          </dd>
          <span>
            {contrast?.wiki_led
              ? `${copy.wikiLed}: ${countryLabel(contrast.wiki_led.country, locale)} (+${numFmt.format(Math.abs(contrast.wiki_led.gap))}pp)`
              : copy.noContrast}
          </span>
        </div>
      </dl>

      {/* Interactive SVG Choropleth Map + Tooltip */}
      <div className="product-result-card world-map-card">
        <div className="world-map-stage">
          <svg
            viewBox={WORLD_VIEWBOX}
            role="img"
            aria-label={`${copy.title}: ${data.topic}`}
            className="world-map-svg"
          >
            {WORLD_COUNTRIES.map(shape => {
              const cell = activeMap[shape.code];
              const isHovered = hoveredCode === shape.code;
              return (
                <path
                  key={shape.code}
                  d={shape.d}
                  fill={choroplethFill(cell?.intensity)}
                  className={`world-country-path ${cell ? 'is-measured' : ''} ${isHovered ? 'is-hovered' : ''}`}
                  tabIndex={cell ? 0 : -1}
                  role={cell ? 'button' : undefined}
                  aria-label={cell
                    ? `${countryLabel(shape.code, locale)}: #${cell.rank}, ${numFmt.format(cell.share_percent)}%`
                    : countryLabel(shape.code, locale)}
                  onMouseEnter={() => setHoveredCode(shape.code)}
                  onMouseLeave={() => setHoveredCode(null)}
                  onFocus={() => setHoveredCode(shape.code)}
                  onBlur={() => setHoveredCode(null)}
                />
              );
            })}
            {/* Luminous hotspot pulse markers on top-3 measured regions */}
            {WORLD_COUNTRIES.filter(s => activeMap[s.code] && activeMap[s.code].rank <= 3).map(shape => {
              const cell = activeMap[shape.code];
              const isTop = cell.rank === 1;
              return (
                <g key={`pin-${shape.code}`} className="world-hotspot-pin" pointerEvents="none">
                  <circle cx={shape.cx} cy={shape.cy} r={isTop ? 9 : 6.5} className="world-hotspot-halo" />
                  <circle cx={shape.cx} cy={shape.cy} r={isTop ? 3.5 : 2.6} className="world-hotspot-dot" />
                </g>
              );
            })}
          </svg>

          {/* Instant Readout Bar / Tooltip */}
          <div className="world-tooltip-bar" role="status" aria-live="polite">
            {hoveredCode ? (
              hoveredCell ? (
                <>
                  <strong>
                    {layer === 'wikipedia' && hoveredCell.label_tr
                      ? (locale === 'tr' ? hoveredCell.label_tr : hoveredCell.label_en)
                      : countryLabel(hoveredCode, locale)}
                  </strong>
                  <span>#{hoveredCell.rank}</span>
                  <span>
                    {layer === 'trends'
                      ? `${numFmt.format(hoveredCell.value)} ${copy.scoreUnit}`
                      : `${intFmt.format(hoveredCell.value)} ${copy.viewsUnit}`}
                  </span>
                  <span>{copy.share}: {numFmt.format(hoveredCell.share_percent)}%</span>
                  {hoveredCell.peak_day && <span>{copy.peakDay}: {hoveredCell.peak_day}</span>}
                </>
              ) : (
                <span>{countryLabel(hoveredCode, locale)} · —</span>
              )
            ) : (
              <span className="world-hover-hint">{copy.hoverHint}</span>
            )}
          </div>
        </div>

        {/* Sequential Ramp Legend */}
        <div className="world-map-legend" aria-hidden="true">
          <span>{copy.legendLow}</span>
          <i className="world-ramp-bar" />
          <span>{copy.legendHigh}</span>
        </div>

        <p className="world-map-note">ⓘ {activeNote}</p>
      </div>

      {/* Interactive Top-10 Ranked Horizontal Bar Strip synced with Map Hover */}
      <section className="product-result-card world-top10-card" aria-labelledby="world-top10-heading">
        <h3 id="world-top10-heading">{layer === 'trends' ? copy.top10Trends : copy.top10Wiki}</h3>
        <ul className="world-top10-list">
          {topList.map(row => (
            <li
              key={row.key}
              className={`world-top10-row ${hoveredCode === row.country ? 'is-hovered' : ''}`}
              onMouseEnter={() => setHoveredCode(row.country)}
              onMouseLeave={() => setHoveredCode(null)}
            >
              <div className="world-top10-meta">
                <span className="world-top10-rank">#{row.rank}</span>
                {row.url ? (
                  <a href={row.url} target="_blank" rel="noreferrer" className="entry-link">{row.label}</a>
                ) : (
                  <strong>{row.label}</strong>
                )}
                <span className="world-top10-val">{row.valueText} ({numFmt.format(row.share)}%)</span>
              </div>
              <div className="world-top10-track" aria-hidden="true">
                <span
                  className="world-top10-fill"
                  style={{
                    width: `${Math.max(4, Math.min(100, row.intensity))}%`,
                    background: choroplethFill(row.intensity),
                  }}
                />
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

/** Lazy-loaded Global Attention Map Panel wired inside a run (e.g. 4th Tab of Unified 360°). */
export function RunGlobalAttentionPanel({
  runId,
  active,
  fallback,
}: {
  runId: string;
  active: boolean;
  fallback?: GeoMapFallbackParams;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = geoMapCopy[locale];
  const registerGeoMap = useRegisterGeoMap();
  const [panelState, setPanelState] = useState<GeoMapPanelState>({
    status: 'idle',
    data: null,
    error: null,
  });
  const [retryCount, setRetryCount] = useState(0);
  const loaderRef = useRef<ReturnType<typeof createGeoMapLoader> | null>(null);
  if (loaderRef.current === null) {
    loaderRef.current = createGeoMapLoader();
  }
  const prevRunIdRef = useRef(runId);
  const registerRef = useRef(registerGeoMap);
  const fallbackRef = useRef(fallback);

  useEffect(() => {
    registerRef.current = registerGeoMap;
    fallbackRef.current = fallback;
  }, [registerGeoMap, fallback]);

  useEffect(() => {
    const loader = loaderRef.current!;
    if (prevRunIdRef.current !== runId) {
      prevRunIdRef.current = runId;
      loader.reset();
    }
    if (!active) return;
    return loader.start({
      runId,
      fallback: fallbackRef.current,
      requester: (path, opts) => workspaceRequest<GlobalAttentionResponse>(path, opts),
      timeoutMs: GEO_MAP_CLIENT_TIMEOUT_MS,
      onState: setPanelState,
      onSuccess: res => registerRef.current?.(res),
    });
  }, [active, runId, retryCount]);

  function handleRetry() {
    loaderRef.current?.reset();
    setPanelState({status: 'loading', data: null, error: null});
    setRetryCount(c => c + 1);
  }

  if (panelState.status === 'loading' || (active && panelState.status === 'idle' && !panelState.data)) {
    return (
      <div className="product-result-card world-map-skeleton" role="status">
        <span className="event-analyst-pulse" aria-hidden="true" />
        <p>{copy.loading}</p>
      </div>
    );
  }
  if (panelState.status === 'error' && panelState.error) {
    return (
      <div className="product-result-card">
        <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[locale], panelState.error)}</p>
        <div className="product-actions no-print" style={{marginTop: '.75rem'}}>
          <button
            type="button"
            className="entry-action"
            data-testid="geo-map-retry"
            onClick={handleRetry}
          >
            {copy.retry}
          </button>
        </div>
      </div>
    );
  }
  if (!panelState.data) return null;
  return <GlobalAttentionMapView data={panelState.data} />;
}

/** Standalone Global Spread Map Explorer for /research?preset=geo-map or quick Home jump. */
export function StandaloneGlobalMapForm({
  active = true,
  initialTopic = '',
}: {
  active?: boolean;
  initialTopic?: string;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = geoMapCopy[locale];
  const [topic, setTopic] = useState(initialTopic);
  const [language, setLanguage] = useState<'tr' | 'en'>(locale);
  const [windowMode, setWindowMode] = useState<'30d' | '60d' | '90d'>('30d');
  const [data, setData] = useState<GlobalAttentionResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!active) return null;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (loading || topic.trim().length < 2) return;
    setLoading(true);
    setError(null);
    try {
      const res = await workspaceRequest<GlobalAttentionResponse>('geo-map', {
        method: 'POST',
        data: {topic: topic.trim(), language, window: windowMode},
        signal: AbortSignal.timeout(GEO_MAP_CLIENT_TIMEOUT_MS),
      });
      setData(res);
    } catch (err) {
      setError(err instanceof WorkspaceError ? err.message : 'provider_unavailable');
    } finally {
      setLoading(false);
    }
  }

  return (
    <section id="global-map-explorer" aria-labelledby="global-map-heading">
      <form className="study-form studio-card-form" onSubmit={submit}>
        <div className="studio-form-head">
          <h2 id="global-map-heading">{copy.title}</h2>
          <p>{copy.subtitle}</p>
        </div>
        <fieldset disabled={loading}>
          <div className="study-months">
            <label htmlFor="geomap-topic" style={{flex: '2 1 240px'}}>
              {locale === 'tr' ? 'Konu' : 'Topic'}
              <input
                id="geomap-topic"
                required
                minLength={2}
                maxLength={120}
                placeholder={copy.standalonePlaceholder}
                value={topic}
                onChange={e => setTopic(e.target.value)}
              />
            </label>
            <label htmlFor="geomap-lang">
              {locale === 'tr' ? 'Başlangıç Wikipedia Dili' : 'Base Wikipedia'}
              <select id="geomap-lang" value={language} onChange={e => setLanguage(e.target.value as 'tr' | 'en')}>
                <option value="tr">TR</option>
                <option value="en">EN</option>
              </select>
            </label>
            <label htmlFor="geomap-window">
              {locale === 'tr' ? 'Dönem' : 'Window'}
              <select id="geomap-window" value={windowMode} onChange={e => setWindowMode(e.target.value as '30d' | '60d' | '90d')}>
                <option value="30d">30d</option>
                <option value="60d">60d</option>
                <option value="90d">90d</option>
              </select>
            </label>
          </div>
          <div className="quick-pick-row" role="group" aria-label={locale === 'tr' ? 'Hızlı konu seçimi' : 'Quick-pick topics'}>
            {QUICK_PICK_TOPICS[language].map(chip => (
              <button
                key={chip}
                type="button"
                className={topic === chip ? 'quick-pick-chip is-active' : 'quick-pick-chip'}
                onClick={() => {setTopic(chip); setError(null);}}
              >
                {chip}
              </button>
            ))}
          </div>
          <div className="studio-form-footer">
            <button type="submit" className="entry-action">{copy.standaloneButton}</button>
          </div>
        </fieldset>
        {loading && <p className="studio-running-status" role="status">{copy.loading}</p>}
        {error && <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[locale], error)}</p>}
      </form>
      {data && <div style={{marginTop: '1.25rem'}}><GlobalAttentionMapView data={data} /></div>}
    </section>
  );
}
