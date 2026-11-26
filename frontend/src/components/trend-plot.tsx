import {trendPath, type TrendPoint} from '@/lib/trends-research';
import type {SeriesAnomaly} from '@/lib/series-analysis';

type Props = {
  points: TrendPoint[];
  ticks: number[];
  chartLabel: string;
  formatDate: (date: string) => string;
  formatValue: (value: number) => string;
  comparison?: TrendPoint[];
  activeIndex?: number;
  onSelect?: (index: number) => void;
  anomalies?: SeriesAnomaly[];
  onAnomalyClick?: (anomaly: SeriesAnomaly, index: number) => void;
};

const plotTop = -12;
const plotHeight = 224;

export function TrendPlot({
  points, ticks, chartLabel, formatDate, formatValue, comparison, activeIndex, onSelect, anomalies, onAnomalyClick,
}: Props) {
  const position = points.map(point => Date.parse(point.date));
  const span = position[position.length - 1] - position[0];
  const x = (index: number) => span ? 20 + (position[index] - position[0]) * 760 / span : 400;
  const gapWidth = (index: number) => Math.min(24, (index > 0 ? x(index) - x(index - 1) : Infinity) * .8,
    (index < points.length - 1 ? x(index + 1) - x(index) : Infinity) * .8);
  const divisor = Math.max(Math.abs(ticks[0]), Math.abs(ticks[ticks.length - 1])) || 1;
  const lower = ticks[ticks.length - 1] / divisor;
  const upper = ticks[0] / divisor;
  const y = (value: number) => upper === lower ? 100 : 200 * (upper - value / divisor) / (upper - lower);
  const series = comparison ? [points, comparison] : [points];

  // Map detected anomalies onto chart point coordinates (deduplicated by date+value)
  const anomalyMarkers: {anomaly: SeriesAnomaly; index: number; cx: number; cy: number}[] = [];
  if (anomalies && anomalies.length > 0) {
    const seen = new Set<string>();
    for (const anomaly of anomalies) {
      let idx = points.findIndex(p => p.date === anomaly.date);
      if (idx < 0) idx = points.findIndex(p => p.date.slice(0, 10) === anomaly.date.slice(0, 10));
      if (idx < 0) continue;
      const p0 = points[idx];
      const p1 = comparison?.[idx];
      let targetVal: number | null = null;
      if (p0?.value !== null && p0?.value === anomaly.value) targetVal = p0.value;
      else if (p1 && p1.value !== null && p1.value === anomaly.value) targetVal = p1.value;
      else if (p0?.value !== null && p1?.value != null) targetVal = Math.max(p0.value, p1.value);
      else targetVal = p0?.value ?? p1?.value ?? null;
      if (targetVal === null) continue;
      const key = `${idx}:${targetVal}`;
      if (seen.has(key)) continue;
      seen.add(key);
      anomalyMarkers.push({anomaly, index: idx, cx: x(idx), cy: y(targetVal)});
    }
  }

  return (
    <div className="trend-chart">
      <div className="trend-y" aria-hidden="true">
        {ticks.map(tick => <span key={tick} style={{top: `${(y(tick) - plotTop) / plotHeight * 100}%`}}>{formatValue(tick)}</span>)}
      </div>
      <div className="trend-plot">
        <svg role="img" aria-label={chartLabel} viewBox={`0 ${plotTop} 800 ${plotHeight}`} preserveAspectRatio="none"
          className={onSelect ? 'trend-interactive' : undefined}
          onClick={onSelect ? event => {
            const bounds = event.currentTarget.getBoundingClientRect();
            const clicked = ((event.clientX - bounds.left) / bounds.width) * 800;
            let nearest = 0;
            for (let index = 1; index < points.length; index++) {
              if (Math.abs(x(index) - clicked) < Math.abs(x(nearest) - clicked)) nearest = index;
            }
            onSelect(nearest);
          } : undefined}>
          {ticks.map(tick => <line key={tick} x1="0" x2="800" y1={y(tick)} y2={y(tick)} className="trend-grid-line" vectorEffect="non-scaling-stroke" />)}
          {activeIndex !== undefined && <line x1={x(activeIndex)} x2={x(activeIndex)} y1="0" y2="200"
            className="trend-cursor" vectorEffect="non-scaling-stroke" />}
          {series.map((line, seriesIndex) => <g key={seriesIndex} className={seriesIndex ? 'trend-secondary' : undefined}>
            {line.map(({date, status}, index) => {
              if (status === 'observed') return null;
              const width = gapWidth(index);
              return <rect key={date} data-gap={status} x={x(index) - width / 2} y={comparison ? 100 * seriesIndex : 0}
                width={width} height={comparison ? 100 : 200} className={'trend-gap ' + status} />;
            })}
            <path d={trendPath(line, x, y)} className="trend-line" vectorEffect="non-scaling-stroke" />
            {line.map(({date, value}, index) => value !== null && (
              <circle key={date} cx={x(index)} cy={y(value)} r={index === activeIndex ? 7 : 4}
                className="trend-dot" vectorEffect="non-scaling-stroke" />
            ))}
          </g>)}
          {anomalyMarkers.map(({anomaly, index, cx, cy}) => {
            const tooltip = [
              formatDate(anomaly.date),
              anomaly.series_label,
              formatValue(anomaly.value),
              anomaly.ratio ? `${anomaly.ratio}×` : null,
            ].filter(Boolean).join(' · ');
            return (
              <g key={`anom-${anomaly.date}-${anomaly.series_label}`}
                className={`trend-anomaly-group ${anomaly.kind === 'drop' ? 'is-drop' : 'is-spike'}`}
                data-testid="trend-anomaly-pin"
                onClick={event => {
                  event.stopPropagation();
                  onSelect?.(index);
                  onAnomalyClick?.(anomaly, index);
                }}>
                <title>{tooltip}</title>
                <circle cx={cx} cy={cy} r={11} className="trend-anomaly-halo" vectorEffect="non-scaling-stroke" />
                <circle cx={cx} cy={cy} r={5.5} className="trend-anomaly-pin" vectorEffect="non-scaling-stroke" />
              </g>
            );
          })}
        </svg>
        <div className="trend-x" aria-hidden="true">
          <span>{formatDate(points[0].date)}</span>
          {points.length > 2 && <span>{formatDate(points[Math.floor(points.length / 2)].date)}</span>}
          {points.length > 1 && <span>{formatDate(points[points.length - 1].date)}</span>}
        </div>
      </div>
    </div>
  );
}
