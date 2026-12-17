'use client';

import {useRef, useState, type DragEvent, type FormEvent} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {liveDiscourseCopy, type HissiyatDimensionId} from '@/lib/live-discourse';
import {splitLabeledBullet} from '@/lib/monthly-pulse';
import type {NlpEngineOption} from '@/lib/nlp-telemetry';
import {
  FLOW_CHART_VIEWBOX,
  FLOW_DIMENSION_META,
  TEXT_LAB_MAX_CHARS,
  TEXT_LAB_MAX_FILE_BYTES,
  TEXT_LAB_SAMPLES,
  buildFlowChartColumns,
  textLabCopy,
  type TextLabBriefResponse,
  type TextLabResult,
  type TextLabScope,
} from '@/lib/text-lab';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Run} from '@/lib/research-workspace';
import {useRegisterDiscourseBrief} from './export-toolbar';
import {NlpEngineSelector, NlpTelemetryBadge} from './nlp-telemetry';
import {ResearchResultLayout} from './research-result-layout';

type TextLabTab = 'overview' | 'themes' | 'segments';
type SegmentFilter = 'all' | HissiyatDimensionId | 'neutral_informational';

const dimensionOrder: HissiyatDimensionId[] = ['need_question', 'positive_support', 'concern_critique', 'experience'];

function encodeBytesBase64(bytes: Uint8Array): string {
  let binary = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

export function TextLabForm() {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = textLabCopy[locale];
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [title, setTitle] = useState('');
  const [language, setLanguage] = useState<'auto' | 'tr' | 'en'>('auto');
  const [segmentation, setSegmentation] = useState<'auto' | 'article' | 'corpus'>('auto');
  const [nlpEngine, setNlpEngine] = useState<NlpEngineOption>('auto');
  const [csvColumn, setCsvColumn] = useState('');
  const [pastedText, setPastedText] = useState('');
  const [fileName, setFileName] = useState<string | null>(null);
  const [fileSize, setFileSize] = useState<number>(0);
  const [fileBase64, setFileBase64] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const isCsv = Boolean(fileName?.toLowerCase().endsWith('.csv'));

  async function acceptFile(file: File | undefined) {
    if (!file) return;
    setError('');
    if (file.size > TEXT_LAB_MAX_FILE_BYTES) {
      setError('too_large');
      return;
    }
    const lower = file.name.toLowerCase();
    if (!['.txt', '.md', '.markdown', '.csv', '.pdf'].some(ext => lower.endsWith(ext))) {
      setError('text_lab_unsupported_format');
      return;
    }
    const buffer = await file.arrayBuffer();
    setFileBase64(encodeBytesBase64(new Uint8Array(buffer)));
    setFileName(file.name);
    setFileSize(file.size);
  }

  function clearFile() {
    setFileName(null);
    setFileSize(0);
    setFileBase64(null);
    setCsvColumn('');
    if (fileInputRef.current) fileInputRef.current.value = '';
  }

  function applySample(presetId: 'tr_article' | 'en_corpus') {
    const sample = TEXT_LAB_SAMPLES.find(item => item.id === presetId);
    if (!sample) return;
    clearFile();
    setError('');
    setTitle(sample.title);
    setLanguage(sample.language);
    setSegmentation(sample.segmentation);
    setPastedText(sample.text);
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(false);
    void acceptFile(event.dataTransfer.files?.[0]);
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (!fileBase64 && pastedText.trim().length < 10) {
      setError('text_lab_empty_input');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const payload: Record<string, unknown> = {
        language,
        segmentation,
        nlp_engine: nlpEngine,
        ...(title.trim() ? {title: title.trim()} : {}),
        ...(fileBase64
          ? {file_base64: fileBase64, file_name: fileName ?? 'upload.txt', ...(isCsv && csvColumn.trim() ? {csv_column: csvColumn.trim()} : {})}
          : {text: pastedText.slice(0, TEXT_LAB_MAX_CHARS)}),
      };
      const run = await workspaceRequest<Run>('runs/text-lab', {
        method: 'POST',
        data: payload,
        signal: AbortSignal.timeout(62000),
      });
      router.push('/results/' + run.id);
    } catch (failure) {
      setError(failure instanceof WorkspaceError ? failure.message : 'upstream_error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="text-lab-studio" aria-labelledby="text-lab-heading">
      <form className="study-form studio-card-form text-lab-form" onSubmit={onSubmit} noValidate>
        <div className="studio-form-head">
          <p className="obs-eyebrow">{copy.eyebrow}</p>
          <h2 id="text-lab-heading">{copy.title}</h2>
          <p>{copy.subtitle}</p>
        </div>

        <div className="text-lab-samples-bar" role="group" aria-label={copy.samplesLabel}>
          <span className="text-lab-samples-label">{copy.samplesLabel}</span>
          {TEXT_LAB_SAMPLES.map(sample => (
            <button
              key={sample.id}
              type="button"
              className="history-pill"
              data-testid={`text-lab-sample-${sample.id}`}
              disabled={busy}
              onClick={() => applySample(sample.id)}
            >
              {sample.buttonLabel[locale]}
            </button>
          ))}
        </div>

        <fieldset disabled={busy}>
          <label htmlFor="text-lab-title">
            {copy.titleLabel}
            <input
              id="text-lab-title"
              maxLength={160}
              placeholder={copy.titlePlaceholder}
              value={title}
              onChange={e => setTitle(e.target.value)}
            />
          </label>

          <div className="study-months">
            <label htmlFor="text-lab-lang">
              {copy.langLabel}
              <select id="text-lab-lang" value={language} onChange={e => setLanguage(e.target.value as 'auto' | 'tr' | 'en')}>
                <option value="auto">{copy.langAuto}</option>
                <option value="tr">{copy.langTr}</option>
                <option value="en">{copy.langEn}</option>
              </select>
            </label>
            <label htmlFor="text-lab-seg">
              {copy.segLabel}
              <select id="text-lab-seg" value={segmentation} onChange={e => setSegmentation(e.target.value as 'auto' | 'article' | 'corpus')}>
                <option value="auto">{copy.segAuto}</option>
                <option value="article">{copy.segArticle}</option>
                <option value="corpus">{copy.segCorpus}</option>
              </select>
            </label>
            {isCsv && (
              <label htmlFor="text-lab-csv-col">
                {copy.csvColLabel}
                <input
                  id="text-lab-csv-col"
                  maxLength={120}
                  placeholder={copy.csvColPlaceholder}
                  value={csvColumn}
                  onChange={e => setCsvColumn(e.target.value)}
                />
              </label>
            )}
          </div>

          <div
            className={`text-lab-dropzone ${dragActive ? 'is-drag' : ''} ${fileName ? 'has-file' : ''}`}
            onDragOver={e => {e.preventDefault(); setDragActive(true);}}
            onDragLeave={() => setDragActive(false)}
            onDrop={onDrop}
          >
            <input
              ref={fileInputRef}
              id="text-lab-file"
              type="file"
              accept=".txt,.md,.markdown,.csv,.pdf,text/plain,text/markdown,text/csv,application/pdf"
              className="sr-only"
              onChange={e => void acceptFile(e.target.files?.[0])}
            />
            <div className="text-lab-dropzone-head">
              <strong>{copy.uploadLabel}</strong>
              {!fileName ? (
                <p>{copy.uploadDropHint}</p>
              ) : (
                <p className="text-lab-file-pill" data-testid="text-lab-file-pill">
                  <span>{fileName}</span>
                  <small>{(fileSize / 1024).toFixed(1)} KB</small>
                </p>
              )}
            </div>
            <div className="product-actions">
              <button
                type="button"
                className="product-secondary"
                onClick={() => fileInputRef.current?.click()}
              >
                {copy.uploadChoose}
              </button>
              {fileName && (
                <button type="button" className="product-secondary" onClick={clearFile}>
                  {copy.uploadClear}
                </button>
              )}
            </div>
          </div>

          <label htmlFor="text-lab-paste">
            <span className="text-lab-paste-head">
              <span>{copy.pasteLabel}</span>
              <small>{pastedText.length.toLocaleString(locale)} / {TEXT_LAB_MAX_CHARS.toLocaleString(locale)}</small>
            </span>
            <textarea
              id="text-lab-paste"
              rows={8}
              maxLength={TEXT_LAB_MAX_CHARS}
              placeholder={copy.pastePlaceholder}
              value={pastedText}
              onChange={e => {
                setPastedText(e.target.value);
                if (fileBase64) clearFile();
                setError('');
              }}
            />
          </label>

          <NlpEngineSelector
            id="text-lab-nlp-engine"
            value={nlpEngine}
            onChange={setNlpEngine}
            disabled={busy}
          />

          <div className="studio-form-footer">
            <button id="text-lab-submit" type="submit" className="entry-action">
              {copy.runButton}
            </button>
            <span className="studio-privacy-hint">ⓘ {copy.privacyNote}</span>
          </div>
        </fieldset>

        {busy && <p className="studio-running-status" role="status">{copy.running}</p>}
        {error && <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[locale], error)}</p>}
      </form>
    </section>
  );
}

export function TextLabResultView({
  runId,
  scope,
  data,
}: {
  runId: string;
  scope: TextLabScope;
  data: TextLabResult;
}) {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = textLabCopy[uiLocale];
  const dCopy = liveDiscourseCopy[uiLocale];
  const registerDiscourseBrief = useRegisterDiscourseBrief();

  const [activeTab, setActiveTab] = useState<TextLabTab>('overview');
  const [hoveredBin, setHoveredBin] = useState<number | null>(null);
  const [segFilter, setSegFilter] = useState<SegmentFilter>('all');
  const [brief, setBrief] = useState<TextLabBriefResponse | null>(null);
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefError, setBriefError] = useState<string | null>(null);

  const intFmt = new Intl.NumberFormat(uiLocale);
  const numFmt = new Intl.NumberFormat(uiLocale, {maximumFractionDigits: 1});
  const profile = data.hissiyat_profile;
  const byId = new Map(profile.dimensions.map(d => [d.id, d]));
  const neutralCount = profile.neutral_informational_count ?? profile.unclassified_count;
  const neutralPct = profile.neutral_informational_percent ?? 0;

  const flowCols = buildFlowChartColumns(data.flow_bins ?? []);
  const activeCol = hoveredBin !== null ? flowCols.find(c => c.binIndex === hoveredBin) ?? null : null;

  const domLabel = !data.dominant_dimension
    ? '—'
    : data.dominant_dimension.id === 'neutral_informational'
      ? (uiLocale === 'tr' ? 'Nötr / Bilgi' : 'Neutral')
      : dCopy.dimensions[data.dominant_dimension.id].label;

  const filteredSegments = (data.segments ?? []).filter(seg => {
    if (segFilter === 'all') return true;
    if (segFilter === 'neutral_informational') return seg.dimensions.length === 0;
    return seg.dimensions.includes(segFilter);
  });

  async function requestTextBrief() {
    if (briefLoading) return;
    setBriefLoading(true);
    setBriefError(null);
    try {
      const response = await workspaceRequest<TextLabBriefResponse>(`runs/${runId}/text-brief`, {
        method: 'POST',
        data: {language: uiLocale},
        signal: AbortSignal.timeout(48000),
      });
      setBrief(response);
      if (response.brief) {
        registerDiscourseBrief?.({
          mode: 'discourse_brief',
          language: response.language,
          sample_size: response.segment_count,
          sources_active: [],
          ai_status: response.ai_status,
          model_used: response.model_used,
          ai_error: response.ai_error,
          brief: response.brief,
          timing_ms: response.timing_ms,
          cached: response.cached,
        });
      }
    } catch (failure) {
      setBriefError(failure instanceof WorkspaceError ? failure.message : 'upstream_error');
    } finally {
      setBriefLoading(false);
    }
  }

  const leadAnswer = uiLocale === 'tr'
    ? `${intFmt.format(data.segment_count)} segment (${intFmt.format(data.word_count)} ${copy.wordsUnit}) analiz edildi · Baskın ton: ${domLabel}`
    : `${intFmt.format(data.segment_count)} segments (${intFmt.format(data.word_count)} ${copy.wordsUnit}) analyzed · Dominant tone: ${domLabel}`;

  return (
    <ResearchResultLayout
      className="measured-result text-lab-result"
      lead={{
        id: 'text-lab-result',
        questionAsHeading: true,
        badge: copy.badge,
        question: data.title || scope.title,
        answer: leadAnswer,
        scope: `${copy.formatLabels[data.input_mode]} · ${copy.segLabels[data.segmentation]} · ${data.language.toUpperCase()}`,
      }}
      measurementNote={<p>{data.caveat}</p>}
      next={
        <>
          <p>
            {uiLocale === 'tr'
              ? 'Başka bir makale, rapor veya CSV/PDF belgesiyle yeni bir çalışma başlatabilirsiniz.'
              : 'Start another study with a new article, report, or CSV/PDF document.'}
          </p>
          <Link className="entry-link" href="/research?preset=text">
            {uiLocale === 'tr' ? 'Yeni Metin & Makale Çalışması →' : 'New Text & Article Study →'}
          </Link>
        </>
      }
      details={
        <>
          <p>
            <strong>{uiLocale === 'tr' ? 'Aktif NLP Motoru:' : 'Active NLP Engine:'}</strong>{' '}
            {uiLocale === 'tr' ? data.model_label_tr : data.model_label_en} ({data.nlp_engine})
          </p>
          <p>
            <strong>{uiLocale === 'tr' ? 'Tema Kümeleme:' : 'Theme Clustering:'}</strong> {data.theme_method}
          </p>
          <p>
            <strong>{uiLocale === 'tr' ? 'Gizlilik Garantisi:' : 'Privacy Guarantee:'}</strong> {copy.privacyNote}
          </p>
        </>
      }
    >
      {/* Top Badges, NLP Telemetry & 5 Executive KPI Cards */}
      <div className="text-lab-badges-row">
        <span className="pill-badge">{copy.formatLabels[data.input_mode]}</span>
        <span className="pill-badge">{copy.segLabels[data.segmentation]}</span>
        {!data.nlp_telemetry && (
          <span className="pill-badge is-engine" data-testid="text-lab-engine-badge">
            {uiLocale === 'tr' ? data.model_label_tr : data.model_label_en}
          </span>
        )}
        {data.csv_column && <span className="pill-badge">CSV: {data.csv_column}</span>}
        {data.truncated && <span className="pill-badge is-warn">{copy.truncatedNote}</span>}
      </div>
      {data.nlp_telemetry && <NlpTelemetryBadge telemetry={data.nlp_telemetry} />}

      <dl className="unified-kpi-strip text-lab-kpi-strip" data-testid="text-lab-kpis">
        <div className="unified-kpi-card">
          <dt>{copy.kpiSegments}</dt>
          <dd>{intFmt.format(data.segment_count)}</dd>
        </div>
        <div className="unified-kpi-card">
          <dt>{copy.kpiWords}</dt>
          <dd>{intFmt.format(data.word_count)} <small>· ~{numFmt.format(data.estimated_reading_minutes)} {copy.minUnit}</small></dd>
        </div>
        <div className="unified-kpi-card">
          <dt>{copy.kpiDensity}</dt>
          <dd>%{numFmt.format(data.signal_density_pct)}</dd>
        </div>
        <div className="unified-kpi-card">
          <dt>{copy.kpiDominant}</dt>
          <dd className="is-text-val">{domLabel}</dd>
        </div>
        <div className="unified-kpi-card">
          <dt>{copy.kpiThemes}</dt>
          <dd>{intFmt.format(data.themes.length)}</dd>
        </div>
      </dl>

      {/* 3 Focused Tabs (Overview & Themes print sequentially in @media print; raw segments excluded from print/PDF) */}
      <div className="u360-tablist no-print" role="tablist" aria-label={copy.title}>
        <button
          id="tlab-tab-overview"
          type="button"
          role="tab"
          aria-selected={activeTab === 'overview'}
          aria-controls="tlab-panel-overview"
          className={activeTab === 'overview' ? 'u360-tab-btn is-active' : 'u360-tab-btn'}
          onClick={() => setActiveTab('overview')}
        >
          {copy.tabs.overview}
        </button>
        <button
          id="tlab-tab-themes"
          type="button"
          role="tab"
          aria-selected={activeTab === 'themes'}
          aria-controls="tlab-panel-themes"
          className={activeTab === 'themes' ? 'u360-tab-btn is-active' : 'u360-tab-btn'}
          onClick={() => setActiveTab('themes')}
        >
          {copy.tabs.themes}
          <span className="u360-tab-badge">{data.themes.length}</span>
        </button>
        <button
          id="tlab-tab-segments"
          type="button"
          role="tab"
          aria-selected={activeTab === 'segments'}
          aria-controls="tlab-panel-segments"
          className={activeTab === 'segments' ? 'u360-tab-btn is-active' : 'u360-tab-btn'}
          onClick={() => setActiveTab('segments')}
        >
          {copy.tabs.segments}
          <span className="u360-tab-badge is-teal">{data.segments.length}</span>
        </button>
      </div>

      {/* TAB 1: OVERVIEW & FLOW */}
      <section
        id="tlab-panel-overview"
        role="tabpanel"
        aria-labelledby="tlab-tab-overview"
        className="u360-section u360-tab-panel"
        hidden={activeTab !== 'overview'}
      >
        <header className="u360-section-head print-only-head">
          <h2>{copy.tabs.overview}</h2>
        </header>

        {/* Interactive SVG Hissiyat Progression Flow Chart */}
        <section className="product-result-card text-lab-flow-card" aria-labelledby="text-lab-flow-heading">
          <h3 id="text-lab-flow-heading">{copy.flowTitle}</h3>
          <p className="result-chart-note">{copy.flowSubtitle}</p>

          <div className="text-lab-flow-legend" aria-hidden="true">
            {FLOW_DIMENSION_META.map(meta => (
              <span key={meta.id} className="text-lab-legend-chip">
                <i className="obs-dot" style={{background: meta.color}} />
                {uiLocale === 'tr' ? meta.tr : meta.en}
              </span>
            ))}
          </div>

          <div className="text-lab-flow-svg-wrap">
            <svg
              viewBox={`0 0 ${FLOW_CHART_VIEWBOX.width} ${FLOW_CHART_VIEWBOX.height}`}
              role="img"
              aria-label={copy.flowTitle}
              className="text-lab-flow-svg"
              data-testid="text-lab-flow-svg"
            >
              {[0, 50, 100].map(pct => {
                const y = FLOW_CHART_VIEWBOX.padTop + ((100 - pct) / 100) * (FLOW_CHART_VIEWBOX.height - FLOW_CHART_VIEWBOX.padTop - FLOW_CHART_VIEWBOX.padBottom);
                return (
                  <g key={pct}>
                    <line
                      x1={FLOW_CHART_VIEWBOX.padLeft}
                      x2={FLOW_CHART_VIEWBOX.width - FLOW_CHART_VIEWBOX.padRight}
                      y1={y}
                      y2={y}
                      className="trend-grid-line"
                    />
                    <text x={FLOW_CHART_VIEWBOX.padLeft - 6} y={y + 4} textAnchor="end" className="text-lab-axis-tick">
                      {pct}%
                    </text>
                  </g>
                );
              })}

              {flowCols.map(col => {
                const active = hoveredBin === col.binIndex;
                return (
                  <g
                    key={col.binIndex}
                    tabIndex={0}
                    className={active ? 'text-lab-flow-col is-active' : 'text-lab-flow-col'}
                    onMouseEnter={() => setHoveredBin(col.binIndex)}
                    onMouseLeave={() => setHoveredBin(null)}
                    onFocus={() => setHoveredBin(col.binIndex)}
                    onBlur={() => setHoveredBin(null)}
                  >
                    <title>
                      {`${uiLocale === 'tr' ? col.labelTr : col.labelEn} (${col.segmentCount} seg · ${col.signalDensityPct}%)`}
                    </title>
                    {col.stacks.map(st => st.height > 0 && (
                      <rect
                        key={st.id}
                        x={col.x}
                        y={st.y}
                        width={col.width}
                        height={st.height}
                        rx={2}
                        fill={st.color}
                        fillOpacity={active ? 1 : 0.86}
                      />
                    ))}
                    <text
                      x={col.x + col.width / 2}
                      y={FLOW_CHART_VIEWBOX.height - 12}
                      textAnchor="middle"
                      className="text-lab-axis-tick"
                    >
                      {col.binIndex}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>

          <div className="world-tooltip-bar text-lab-hover-bar" aria-live="polite">
            {activeCol ? (
              <>
                <strong>{uiLocale === 'tr' ? activeCol.labelTr : activeCol.labelEn}</strong>
                <span>({numFmt.format(activeCol.startPct)}%–{numFmt.format(activeCol.endPct)}% · N={activeCol.segmentCount})</span>
                {activeCol.stacks.filter(s => s.count > 0).map(s => {
                  const meta = FLOW_DIMENSION_META.find(m => m.id === s.id)!;
                  return (
                    <span key={s.id} className="text-lab-hover-pill">
                      <i className="obs-dot" style={{background: meta.color}} />
                      {uiLocale === 'tr' ? meta.tr : meta.en}: {s.count} ({numFmt.format(s.share)}%)
                    </span>
                  );
                })}
              </>
            ) : (
              <span className="world-hover-hint">{copy.flowHoverHint}</span>
            )}
          </div>
        </section>

        {/* 4-Dimension Hissiyat Horizontal Bars */}
        <section className="product-result-card hissiyat-profile-card" aria-labelledby="text-lab-hissiyat-heading">
          <h3 id="text-lab-hissiyat-heading">{copy.hissiyatTitle}</h3>
          <ul className="hissiyat-bars">
            {dimensionOrder.map(dimId => {
              const dim = byId.get(dimId) ?? {id: dimId, count: 0, share_percent: 0};
              const width = dim.count > 0 ? Math.max(4, Math.min(100, dim.share_percent)) : 0;
              return (
                <li key={dimId} className={`hissiyat-bar-row is-${dimId}`}>
                  <div className="hissiyat-bar-label">
                    <span>{dCopy.dimensions[dimId].label}</span>
                    <span className="hissiyat-bar-stat">
                      {intFmt.format(dim.count)} ({numFmt.format(dim.share_percent)}%)
                    </span>
                  </div>
                  <div className="hissiyat-bar-track" aria-hidden="true">
                    <span className={`hissiyat-bar-fill is-${dimId}`} style={{width: `${width}%`}} />
                  </div>
                </li>
              );
            })}
            <li className="hissiyat-bar-row is-neutral">
              <div className="hissiyat-bar-label">
                <span>{uiLocale === 'tr' ? 'Nötr / Bilgilendirici' : 'Neutral / Informational'}</span>
                <span className="hissiyat-bar-stat">
                  {intFmt.format(neutralCount)} ({numFmt.format(neutralPct)}%)
                </span>
              </div>
              <div className="hissiyat-bar-track" aria-hidden="true">
                <span className="hissiyat-bar-fill" style={{width: `${neutralCount > 0 ? Math.max(4, Math.min(100, neutralPct)) : 0}%`}} />
              </div>
            </li>
          </ul>
        </section>
      </section>

      {/* TAB 2: THEMES & AI SYNTHESIS */}
      <section
        id="tlab-panel-themes"
        role="tabpanel"
        aria-labelledby="tlab-tab-themes"
        className="u360-section u360-tab-panel"
        hidden={activeTab !== 'themes'}
      >
        <header className="u360-section-head print-only-head">
          <h2>{copy.tabs.themes}</h2>
        </header>

        <section className="product-result-card hissiyat-themes-card" aria-labelledby="text-lab-themes-heading">
          <h3 id="text-lab-themes-heading">{copy.themesTitle}</h3>
          {data.themes.length > 0 && (
            <div className="theme-cluster-grid">
              {data.themes.map(theme => (
                <article key={theme.id} className="theme-card">
                  <header className="theme-card-head">
                    <h4>{theme.label}</h4>
                    <span className="theme-card-size">{theme.size} ({numFmt.format(theme.share_percent)}%)</span>
                  </header>
                  {theme.keywords.length > 0 && (
                    <ul className="theme-keyword-pills">
                      {theme.keywords.map(word => <li key={word}>{word}</li>)}
                    </ul>
                  )}
                </article>
              ))}
            </div>
          )}

          {data.top_keywords.length > 0 && (
            <div style={{marginTop: '1rem'}}>
              <h4>{copy.keywordsTitle}</h4>
              <ul className="theme-keyword-pills">
                {data.top_keywords.map(kw => (
                  <li key={kw.term}>
                    {kw.term} <span className="kw-count">({kw.doc_count})</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>

        <section className="product-result-card event-analyst" aria-labelledby="text-lab-ai-heading">
          <div className="event-analyst-header">
            <div>
              <h3 id="text-lab-ai-heading">{copy.aiTitle}</h3>
              <p className="event-analyst-subtitle">{copy.aiSubtitle}</p>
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
              data-testid="text-lab-ai-btn"
              disabled={briefLoading}
              onClick={() => void requestTextBrief()}
            >
              {briefLoading ? copy.aiRunning : copy.aiButton}
            </button>
          </div>
          {briefError && <p className="study-error" role="alert">{workspaceMessage(workspaceCopy[uiLocale], briefError)}</p>}
          {brief?.ai_status === 'key_missing' && <p className="entry-note">{copy.aiKeyMissing}</p>}
          {brief?.ai_status === 'insufficient_sample' && <p className="entry-note">{copy.aiInsufficient}</p>}
          {brief?.ai_status === 'provider_error' && (
            <p className="study-error" role="alert">
              {workspaceMessage(workspaceCopy[uiLocale], brief.ai_error?.code ?? 'gemini_unavailable')}
              {brief.ai_error?.detail ? ` (${brief.ai_error.detail})` : ''}
            </p>
          )}
          {brief?.brief && (
            <div className="event-analyst-output" data-testid="text-lab-ai-output">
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
      </section>

      {/* TAB 3: ANONYMIZED SEGMENTS (excluded from @media print PDF export for privacy) */}
      <section
        id="tlab-panel-segments"
        role="tabpanel"
        aria-labelledby="tlab-tab-segments"
        className="u360-section u360-tab-panel no-print"
        hidden={activeTab !== 'segments'}
      >
        <section className="product-result-card">
          <h3>{copy.segmentsTitle}</h3>
          <p className="result-chart-note">{copy.segmentsPrivacy}</p>

          {data.excerpts_stripped_on_save ? (
            <div className="entry-note" data-testid="text-lab-stripped-notice">
              <strong>{copy.segmentsStrippedTitle}</strong>
              <p>{copy.segmentsStrippedBody}</p>
            </div>
          ) : (
            <>
              <div className="history-kind-pills no-print" role="group" aria-label={copy.segmentsTitle} style={{marginBottom: '.85rem'}}>
                {([
                  {id: 'all', label: copy.filterAll},
                  {id: 'experience', label: dCopy.dimensions.experience.label},
                  {id: 'need_question', label: dCopy.dimensions.need_question.label},
                  {id: 'concern_critique', label: dCopy.dimensions.concern_critique.label},
                  {id: 'positive_support', label: dCopy.dimensions.positive_support.label},
                  {id: 'neutral_informational', label: copy.filterNeutral},
                ] as const).map(pill => (
                  <button
                    key={pill.id}
                    type="button"
                    className={segFilter === pill.id ? 'history-pill is-active' : 'history-pill'}
                    onClick={() => setSegFilter(pill.id)}
                  >
                    {pill.label}
                  </button>
                ))}
              </div>

              {filteredSegments.length === 0 ? (
                <p className="result-chart-note">{copy.noFilterMatches}</p>
              ) : (
                <ul className="discourse-excerpt-list">
                  {filteredSegments.map(seg => (
                    <li key={seg.id} className="discourse-excerpt-card">
                      <div className="discourse-excerpt-meta">
                        <span className="discourse-source-tag">#{seg.index} · %{numFmt.format(seg.pos_pct)}</span>
                        {seg.dimensions.length === 0 ? (
                          <span className="hissiyat-pill">{copy.filterNeutral}</span>
                        ) : (
                          seg.dimensions.map(dim => (
                            <span key={dim} className={`hissiyat-pill is-${dim}`}>
                              {dCopy.dimensions[dim].label}
                            </span>
                          ))
                        )}
                      </div>
                      <p>{seg.text}</p>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>
      </section>
    </ResearchResultLayout>
  );
}
