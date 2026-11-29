type Window = {start: string; end: string; mean: number};
export type SeriesAnomaly = {
  date: string; value: number; baseline: number; ratio: number | null;
  z_score: number; series_label: string; kind: 'peak' | 'surge' | 'drop';
  is_sustained_plateau?: boolean;
};
export type SeriesDivergence = {
  date: string; leader: string; other: string; leader_value: number; other_value: number;
  leader_z: number; other_z: number; gap_z: number;
};
export type PeakLag = {
  first_series: string; second_series: string; first_peak_date: string; second_peak_date: string;
  lag_days: number; abs_lag_days: number; lead_series: string | null;
};
export type SeriesSummary = {
  slots: number; used: number; excluded: number; total: number | null; mean: number | null; median: number | null;
  peak: {date: string; value: number} | null; trough: {date: string; value: number} | null;
  windows: {first: Window; last: Window; difference: number; relative_percent: number | null} | null;
  window_unavailable: 'cadence' | 'short' | 'gaps' | null;
  sustained: {weeks: Window[]; direction: 'rising' | 'falling' | 'mixed'} | null;
  unusual: {from: string; to: string; difference: number}[]; unusual_count: number; daily_threshold: number | null;
};
export type SeriesAnalysis = {
  version: 'observed-daily-windows-v1'; unit: 'pageviews' | 'explore_index_points' | 'trends_api_index';
  cadence: string; series: SeriesSummary[]; ai_reviewed: boolean; ai_available: boolean;
  aligned: {days: number; mean_difference: number; total_difference: number | null} | null;
  anomalies?: SeriesAnomaly[];
  divergences?: SeriesDivergence[];
  peak_lag?: PeakLag | null;
};
export const followUps = {
  coverage: 'repeat_complete', zero_baseline: 'choose_nonzero_window', difference: 'repeat_aligned',
  sustained: 'check_adjacent_weeks', unusual: 'check_adjacent_days', windows: 'check_adjacent_weeks',
  flat: 'extend_period', descriptive: 'collect_more',
} as const;
export type Focus = keyof typeof followUps;
export type SeriesDecision = {run_id: string; model: 'hissiyat-qwen3-1.7b'; focus: Focus; follow_up: typeof followUps[Focus]};

export function allowedFocus(focus: Focus, analysis: SeriesAnalysis) {
  const lines = analysis.series;
  switch (focus) {
    case 'coverage': return lines.some(item => item.excluded > 0);
    case 'zero_baseline': return analysis.unit === 'pageviews' && lines.some(item => item.windows?.first.mean === 0);
    case 'difference': return analysis.aligned !== null && analysis.aligned.mean_difference !== 0;
    case 'sustained': return lines.some(item => item.sustained && item.sustained.direction !== 'mixed');
    case 'unusual': return lines.some(item => item.unusual_count > 0);
    case 'windows': return lines.some(item => item.windows && item.windows.difference !== 0);
    case 'flat': return lines.some(item => item.peak && item.peak.value === item.trough?.value);
    case 'descriptive': return lines.some(item => item.used > 0);
  }
}
