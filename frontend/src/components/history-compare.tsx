'use client';

import {useLocale} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {formatPeakLagText} from '@/lib/event-analyst';
import {liveDiscourseCopy, type HissiyatDimensionId} from '@/lib/live-discourse';
import {
  formatDurationCompact, formatSimpleEnginePill, isHybridGpuEngine, nlpCopy, shortModelTag,
} from '@/lib/nlp-telemetry';
import type {CompareSummary, RunItem} from '@/lib/research-workspace';

const compareCopy = {
  tr: {
    title: 'Yan Yana Kayıt Karşılaştırması',
    close: 'Karşılaştırmayı Kapat',
    open: 'Kaydı Aç ↗',
    studyKind: 'Çalışma Türü',
    dateWindow: 'Tarih Aralığı',
    languageGeo: 'Dil / Bölge',
    peakPrimary: 'Birincil Zirve İlgi',
    peakSecondary: 'İkincil Zirve İlgi',
    editActivity: 'Wikipedia Düzenleme',
    anomalies: 'Tespit Edilen Anomaliler',
    peakLag: 'Öncülük / Gecikme',
    discourseSample: 'Söylem Örneklemi (N)',
    hissiyatCompare: '4 Boyutlu Hissiyat Karşılaştırması',
    themes: 'Öne Çıkan Temalar',
    notesTags: 'Not ve Etiketler',
    neutral: 'Nötr / Bilgi Paylaşımı',
    edits: 'düzenleme',
    none: '—',
  },
  en: {
    title: 'Side-by-Side Run Comparison',
    close: 'Close Comparison',
    open: 'Open Study ↗',
    studyKind: 'Study Type',
    dateWindow: 'Date Window',
    languageGeo: 'Language / Region',
    peakPrimary: 'Primary Peak Attention',
    peakSecondary: 'Secondary Peak Attention',
    editActivity: 'Wikipedia Edit Activity',
    anomalies: 'Detected Anomalies',
    peakLag: 'Lead / Lag Timing',
    discourseSample: 'Discourse Sample (N)',
    hissiyatCompare: '4-Dimension Hissiyat Comparison',
    themes: 'Top Themes',
    notesTags: 'Notes & Tags',
    neutral: 'Neutral / Informational',
    edits: 'edits',
    none: '—',
  },
} as const;

const dimOrder: HissiyatDimensionId[] = ['need_question', 'positive_support', 'concern_critique', 'experience'];

function formatPeak(peak: CompareSummary['primary_peak'], locale: 'tr' | 'en'): string {
  if (!peak || peak.value === null || peak.value === undefined) return '—';
  const num = new Intl.NumberFormat(locale, {maximumFractionDigits: 1}).format(peak.value);
  const unit = peak.unit === 'pageviews'
    ? (locale === 'tr' ? 'görüntüleme' : 'views')
    : peak.unit === 'words'
      ? (locale === 'tr' ? 'kelime' : 'words')
      : '';
  return `${num}${unit ? ` ${unit}` : ''}${peak.date ? ` (${peak.date})` : ''}`;
}

export function HistoryComparePanel({
  runs,
  sourceLabel,
  onClose,
}: {
  runs: [RunItem, RunItem];
  sourceLabel: (item: RunItem) => string;
  onClose: () => void;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = compareCopy[locale];
  const dCopy = liveDiscourseCopy[locale];
  const numFmt = new Intl.NumberFormat(locale, {maximumFractionDigits: 1});
  const [left, right] = runs;
  const hasHissiyat = Boolean(left.compare_summary?.hissiyat_profile || right.compare_summary?.hissiyat_profile);

  const renderMetricRow = (label: string, leftVal: string, rightVal: string) => (
    <tr key={label}>
      <th scope="row">{label}</th>
      <td>{leftVal}</td>
      <td>{rightVal}</td>
    </tr>
  );

  const dateWin = (item: RunItem) => {
    const s = item.compare_summary;
    if (!s?.date_start) return copy.none;
    return s.date_end && s.date_end !== s.date_start ? `${s.date_start} – ${s.date_end}` : s.date_start;
  };

  const langGeo = (item: RunItem) => {
    const parts = [item.compare_summary?.language?.toUpperCase(), item.compare_summary?.geo].filter(Boolean);
    return parts.length ? parts.join(' · ') : copy.none;
  };

  const editText = (item: RunItem) => {
    const ea = item.compare_summary?.edit_activity;
    if (!ea) return copy.none;
    return `${numFmt.format(ea.total_edits)} ${copy.edits}${ea.peak_day ? ` (${ea.peak_day}: ${ea.peak_edits}, ${numFmt.format(ea.peak_ratio)}×)` : ''}`;
  };

  const lagText = (item: RunItem) => {
    const lag = item.compare_summary?.peak_lag;
    return lag ? formatPeakLagText(lag, locale) : copy.none;
  };

  const renderNlpCell = (item: RunItem) => {
    const tel = item.compare_summary?.nlp_telemetry;
    if (!tel) return copy.none;
    const isGpu = Boolean(tel.gpu_accelerated && isHybridGpuEngine(tel.engine));
    const model = shortModelTag(tel.model_id);
    const dur = formatDurationCompact(tel.inference_ms, locale);
    const subtitle = isGpu && model ? `${model} · ${dur}` : dur;
    return (
      <div className="compare-nlp-cell">
        <span className={`nlp-engine-badge ${isGpu ? 'is-gpu' : 'is-cpu'}`}>
          {formatSimpleEnginePill(tel, locale)}
        </span>
        <span className="compare-nlp-sub">{subtitle}</span>
      </div>
    );
  };

  return (
    <section
      className="product-result-card history-compare-panel"
      aria-labelledby="history-compare-heading"
      data-testid="history-compare-panel"
    >
      <header className="history-compare-head">
        <div>
          <h2 id="history-compare-heading">{copy.title}</h2>
        </div>
        <button type="button" className="product-secondary" onClick={onClose}>
          {copy.close}
        </button>
      </header>

      <div className="compare-table-wrap">
        <table className="compare-table">
          <thead>
            <tr>
              <th scope="col" aria-label={copy.studyKind} />
              {[left, right].map(item => (
                <th key={item.id} scope="col" className="compare-col-head">
                  <span className="entry-meta">{sourceLabel(item)}</span>
                  <strong>{item.meta?.custom_title || item.term}</strong>
                  <Link className="entry-link" href={`/results/${item.id}`}>{copy.open}</Link>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {renderMetricRow(copy.dateWindow, dateWin(left), dateWin(right))}
            {renderMetricRow(copy.languageGeo, langGeo(left), langGeo(right))}
            {renderMetricRow(
              copy.peakPrimary,
              left.compare_summary?.primary_peak
                ? `${left.compare_summary.primary_peak.label}: ${formatPeak(left.compare_summary.primary_peak, locale)}`
                : copy.none,
              right.compare_summary?.primary_peak
                ? `${right.compare_summary.primary_peak.label}: ${formatPeak(right.compare_summary.primary_peak, locale)}`
                : copy.none,
            )}
            {(left.compare_summary?.secondary_peak || right.compare_summary?.secondary_peak) && renderMetricRow(
              copy.peakSecondary,
              left.compare_summary?.secondary_peak
                ? `${left.compare_summary.secondary_peak.label}: ${formatPeak(left.compare_summary.secondary_peak, locale)}`
                : copy.none,
              right.compare_summary?.secondary_peak
                ? `${right.compare_summary.secondary_peak.label}: ${formatPeak(right.compare_summary.secondary_peak, locale)}`
                : copy.none,
            )}
            {renderMetricRow(copy.editActivity, editText(left), editText(right))}
            {renderMetricRow(
              copy.anomalies,
              String(left.compare_summary?.anomaly_count ?? 0),
              String(right.compare_summary?.anomaly_count ?? 0),
            )}
            {(left.compare_summary?.peak_lag || right.compare_summary?.peak_lag) && renderMetricRow(
              copy.peakLag,
              lagText(left),
              lagText(right),
            )}
            {renderMetricRow(
              copy.discourseSample,
              left.compare_summary?.discourse_sample != null ? `N = ${numFmt.format(left.compare_summary.discourse_sample)}` : copy.none,
              right.compare_summary?.discourse_sample != null ? `N = ${numFmt.format(right.compare_summary.discourse_sample)}` : copy.none,
            )}
            {(left.compare_summary?.nlp_telemetry || right.compare_summary?.nlp_telemetry) && (
              <tr>
                <th scope="row">{nlpCopy[locale].compareLabel}</th>
                <td>{renderNlpCell(left)}</td>
                <td>{renderNlpCell(right)}</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {hasHissiyat && (
        <div className="compare-hissiyat-block">
          <h3>{copy.hissiyatCompare}</h3>
          <div className="compare-hissiyat-grid">
            {[left, right].map(item => {
              const profile = item.compare_summary?.hissiyat_profile;
              const byId = new Map((profile?.dimensions ?? []).map(d => [d.id, d]));
              const neutralPct = profile?.neutral_informational_percent ?? 0;
              return (
                <div key={item.id} className="compare-hissiyat-col">
                  <h4>{item.meta?.custom_title || item.term}</h4>
                  {!profile ? (
                    <p className="result-chart-note">{copy.none}</p>
                  ) : (
                    <ul className="compare-mini-bars">
                      {dimOrder.map(dimId => {
                        const dim = byId.get(dimId) ?? {id: dimId, count: 0, share_percent: 0};
                        const w = dim.count > 0 ? Math.max(4, Math.min(100, dim.share_percent)) : 0;
                        return (
                          <li key={dimId} className={`hissiyat-bar-row is-${dimId}`}>
                            <div className="hissiyat-bar-label">
                              <span>{dCopy.dimensions[dimId].label}</span>
                              <strong>{numFmt.format(dim.share_percent)}% ({dim.count})</strong>
                            </div>
                            <div className="hissiyat-bar-track" aria-hidden="true">
                              <span className="hissiyat-bar-fill" style={{width: `${w}%`}} />
                            </div>
                          </li>
                        );
                      })}
                      <li className="hissiyat-bar-row is-neutral">
                        <div className="hissiyat-bar-label">
                          <span>{copy.neutral}</span>
                          <strong>{numFmt.format(neutralPct)}%</strong>
                        </div>
                        <div className="hissiyat-bar-track" aria-hidden="true">
                          <span className="hissiyat-bar-fill" style={{width: `${neutralPct > 0 ? Math.max(4, Math.min(100, neutralPct)) : 0}%`}} />
                        </div>
                      </li>
                    </ul>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {(left.compare_summary?.top_themes?.length || right.compare_summary?.top_themes?.length) ? (
        <div className="compare-hissiyat-block">
          <h3>{copy.themes}</h3>
          <div className="compare-hissiyat-grid">
            {[left, right].map(item => (
              <div key={item.id} className="compare-hissiyat-col">
                <h4>{item.meta?.custom_title || item.term}</h4>
                {item.compare_summary?.top_themes?.length ? (
                  <ul className="theme-keyword-pills">
                    {item.compare_summary.top_themes.map(theme => (
                      <li key={theme.label}>
                        {theme.label} <span className="kw-count">({numFmt.format(theme.share_percent)}%)</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="result-chart-note">{copy.none}</p>
                )}
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {(left.meta?.note || left.meta?.tags?.length || right.meta?.note || right.meta?.tags?.length) ? (
        <div className="compare-hissiyat-block">
          <h3>{copy.notesTags}</h3>
          <div className="compare-hissiyat-grid">
            {[left, right].map(item => (
              <div key={item.id} className="compare-hissiyat-col">
                {item.meta?.tags?.length ? (
                  <ul className="theme-keyword-pills">
                    {item.meta.tags.map(tag => <li key={tag}>#{tag}</li>)}
                  </ul>
                ) : null}
                <p className="result-chart-note">{item.meta?.note || copy.none}</p>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
