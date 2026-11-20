import type {EvidencePackage} from './research-interpretation.ts';
import type {TrendsExport} from './trends-csv.ts';

const version = 'research_insights_v1';
const options = {I1: ['persist', 'boundary'], I2: ['recurrence', 'context']} as const;
type ClaimId = keyof typeof options;
export type Priority = typeof options[ClaimId][number];
type Period = {first: string; last: string; n: number; value: number};
type Claim = {id: ClaimId; kind: 'comparison' | 'derived'; method: 'edge_windows' | 'adjacent_reversal'; periods: Period[];
  changes: number[]; evidence: string[]; uncertainty: 'descriptive'};
type Candidate = {id: Priority; kind: 'hypothesis'; evidence: ClaimId; uncertainty: 'unverified'};
export type InsightReport = {
  claims: Claim[]; candidates: Candidate[]; priorities: Priority[] | null;
  coverage: {total: number; usable: number; zero: number; missing: number; suppressed: number};
};

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function priorities(value: unknown, allowed: readonly string[]): Priority[] | null {
  if (!Array.isArray(value) || value.length !== 2 || value[0] === value[1] ||
      value.some(id => typeof id !== 'string' || !allowed.includes(id))) return null;
  return value as Priority[];
}

export function projectInsightPlan(value: unknown, run: string, evidence: string, locale: string) {
  if (!record(value) || Object.keys(value).length !== 6 || value.version !== version || value.run_id !== run ||
      value.package_id !== evidence || value.language !== locale || value.model !== 'hissiyat-qwen3-1.7b') return null;
  const checked = priorities(value.priorities, Object.values(options).flat());
  return checked && {version, run_id: run, package_id: evidence, model: value.model, language: locale, priorities: checked};
}

const close = (number: unknown, expected: number) => typeof number === 'number' && Math.abs(number - expected) < 0.000001;

export function projectInsightReport(value: unknown, run: string, evidence: EvidencePackage, data: TrendsExport): InsightReport | null {
  if (!record(value) || value.version !== version || value.run_id !== run || value.package_id !== evidence.package_id || !record(value.scope) ||
      value.scope.source !== 'google_trends_csv' || value.scope.geography !== evidence.scope.geography ||
      value.scope.start !== data.start || value.scope.end !== data.end || value.scope.interval !== data.interval ||
      value.scope.unit !== 'request_relative_0_to_100' || !Array.isArray(value.claims) || value.claims.length > 2 ||
      !Array.isArray(value.candidates) || !record(value.coverage)) return null;
  const line = data.series.find(item => item.region === evidence.scope.geography);
  const origin = evidence.facts.find(fact => fact.metric === 'csv_origin' && fact.values.measurement === 'request_relative_0_to_100');
  if (!line || !origin || data.term !== evidence.scope.query || data.url !== evidence.source_reference) return null;
  const points = line.points;
  const coverage = {total: points.length, usable: 0, zero: 0, missing: 0, suppressed: 0};
  for (const point of points) {
    if (point.status === 'observed') coverage[point.value === 0 ? 'zero' : 'usable']++;
    else coverage[point.status]++;
  }
  if (Object.entries(coverage).some(([key, count]) => (value.coverage as Record<string, unknown>)[key] !== count)) return null;
  const claims: Claim[] = [];
  const candidates: Candidate[] = [];
  for (const item of value.claims) {
    if (!record(item) || (item.id !== 'I1' && item.id !== 'I2') || claims.some(claim => claim.id === item.id) ||
        !Array.isArray(item.periods) || !Array.isArray(item.changes) || item.uncertainty !== 'descriptive' ||
        !Array.isArray(item.evidence) || item.evidence.length !== 1 || item.evidence[0] !== origin.id) return null;
    const isComparison = item.id === 'I1';
    const kind = isComparison ? 'comparison' : 'derived';
    const method = isComparison ? 'edge_windows' : 'adjacent_reversal';
    if (item.kind !== kind || item.method !== method || item.periods.length !== (isComparison ? 2 : 3)) return null;
    const periods: Period[] = [];
    const locations: number[] = [];
    for (const period of item.periods) {
      if (!record(period) || typeof period.first !== 'string' || typeof period.last !== 'string') return null;
      const n = isComparison ? 3 : 1;
      const index = points.findIndex(point => point.date === period.first);
      if (index < 0 || period.n !== n) return null;
      const window = points.slice(index, index + n);
      if (window.length !== n || window.at(-1)?.date !== period.last ||
          window.some(point => point.status !== 'observed' || point.value === null || point.value <= 0)) return null;
      const mean = window.reduce((sum, point) => sum + (point.value ?? 0), 0) / n;
      if (!close(period.value, mean)) return null;
      locations.push(index);
      periods.push({first: period.first, last: period.last, n, value: mean});
    }
    if (isComparison ? (points.length < 6 || locations[0] !== 0 || locations[1] !== points.length - 3)
      : (locations[1] !== locations[0] + 1 || locations[2] !== locations[1] + 1)) return null;
    const changes = periods.slice(1).map((period, index) => period.value - periods[index].value);
    if (item.changes.length !== changes.length || changes.some((change, index) => Math.abs(change) < 9.999999 ||
      !close((item.changes as unknown[])[index], change)) || (!isComparison && changes[0] * changes[1] >= 0)) return null;
    claims.push({id: item.id, kind, method, periods, changes, evidence: [origin.id], uncertainty: 'descriptive'});
    for (const id of options[item.id]) candidates.push({id, kind: 'hypothesis', evidence: item.id, uncertainty: 'unverified'});
  }
  if (value.candidates.length !== candidates.length || !candidates.every((expected, index) => {
    const received = (value.candidates as unknown[])[index];
    return record(received) && Object.entries(expected).every(([key, item]) => received[key] === item);
  })) return null;
  const saved = priorities(value.priorities, candidates.map(item => item.id));
  if (value.priorities !== null && !saved) return null;
  return {claims, candidates, priorities: saved, coverage};
}
