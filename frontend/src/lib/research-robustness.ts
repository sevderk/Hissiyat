import type {EvidencePackage} from './research-interpretation.ts';
import type {TrendsExport} from './trends-csv.ts';

export const robustnessVersion = 'research_robustness_v1';
const methods = {
  compare_blocks: ['windows', 'halves'],
  exclude_peak: ['halves', 'movement'],
  compare_reversals: ['movement', 'halves'],
  recover_coverage: ['coverage', 'windows'],
} as const;
type Test = keyof typeof methods;
type Evidence = typeof methods[Test][number];
type Plan = {focus: Evidence; counterweight: Evidence; test: Test};
type Coverage = {slots: number; usable: number; zero: number; missing: number; suppressed: number; absent: number};
type Window = {width: number; offset: number; delta: number};
type Halves = {slots: number; used: [number, number]; middle_omitted: boolean; mean_delta: number; median_delta: number; without_max_delta: number};
type Movement = {pairs: number; large_steps: number; median_step: number | null; triples: number; reversals: number; peaks: number};
const statuses = ['consistent_up', 'consistent_down', 'below_threshold', 'sensitive', 'insufficient'] as const;
export type RobustnessReport = {
  first: string; last: string; status: typeof statuses[number]; coverage: Coverage; windows: Window[];
  halves: Halves | null; movement: Movement | null; allowed: Test[]; baseline: Test | null; plan: Plan | null;
};

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

const own = (value: Record<string, unknown>, keys: readonly string[]) =>
  Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
const count = (x: unknown, min: number, max: number): x is number => typeof x === 'number' && Number.isInteger(x) && x >= min && x <= max;
const delta = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x) && Math.abs(x) <= 100;
const method = (x: unknown): x is Test => typeof x === 'string' && Object.hasOwn(methods, x);
const precision = 1_000_000; // The Explore parser accepts up to six decimal places.
const band = (value: number) => value >= 10 ? 1 : value <= -10 ? -1 : 0;
const near = (actual: number, expected: number) => Math.abs(actual - expected) < 0.000001;
const mean = (values: number[]) => values.reduce((sum, value) => sum + value, 0) / values.length;
const median = (values: number[]) => {
  const sorted = [...values].sort((a, b) => a - b);
  return (sorted[Math.floor((sorted.length - 1) / 2)] + sorted[Math.floor(sorted.length / 2)]) / 2;
};

export function projectSynthesis(value: unknown, allowed?: readonly Test[]): Plan | null {
  if (!record(value) || !own(value, ['focus', 'counterweight', 'test']) || !method(value.test) ||
      (allowed && !allowed.includes(value.test))) return null;
  const [focus, counterweight] = methods[value.test];
  return value.focus === focus && value.counterweight === counterweight ? {focus, counterweight, test: value.test} : null;
}

export function projectRobustnessPlan(value: unknown, run: string, evidence: string, allowed?: readonly Test[]) {
  if (!record(value) || !own(value, ['version', 'run_id', 'package_id', 'model', 'plan']) ||
      value.version !== robustnessVersion || value.run_id !== run || value.package_id !== evidence ||
      value.model !== 'hissiyat-qwen3-1.7b') return null;
  const plan = projectSynthesis(value.plan, allowed);
  return plan && {version: robustnessVersion, run_id: run, package_id: evidence, model: value.model, plan};
}

export function projectRobustnessReport(value: unknown, run: string, evidence: EvidencePackage, data: TrendsExport): RobustnessReport | null {
  if (!record(value) || value.version !== robustnessVersion || value.run_id !== run || value.package_id !== evidence.package_id ||
      value.geography !== evidence.scope.geography || evidence.scope.source !== 'google_trends_csv' ||
      value.interval !== data.interval || data.url !== evidence.source_reference || data.term !== evidence.scope.query ||
      !statuses.includes(value.status as RobustnessReport['status'])) return null;
  const points = data.series.find(item => item.region === evidence.scope.geography)?.points;
  const origin = evidence.facts.find(fact => fact.metric === 'csv_origin' && fact.values.measurement === 'request_relative_0_to_100');
  if (!points?.length || !origin || value.origin !== origin.id) return null;
  const first = points[0].date, last = points.at(-1)!.date;
  if (value.first !== first || value.last !== last) return null;
  const days = (date: string) => Date.parse(date) / 86400000;
  const step = data.interval === 'daily' ? 1 : data.interval === 'weekly' ? 7 : 0;
  const span = days(last) - days(first);
  const supported = step !== 0 && span <= 3660 && points.every(point => (days(point.date) - days(first)) % step === 0);
  const slots = supported ? span / step + 1 : points.length;
  const coverage: Coverage = {slots, usable: 0, zero: 0, missing: 0, suppressed: 0, absent: slots - points.length};
  const indexed = new Map<number, number>();
  for (const point of points) {
    if (point.status !== 'observed') coverage[point.status]++;
    else if (!point.value) coverage.zero++;
    else {
      coverage.usable++;
      if (supported) indexed.set((days(point.date) - days(first)) / step, Math.round(point.value * precision));
    }
  }
  const reportedCoverage = value.coverage;
  if (!record(reportedCoverage) || Object.entries(coverage).some(([key, number]) => reportedCoverage[key] !== number)) return null;
  const windows: Window[] = [];
  for (const width of [3, 7, 14]) {
    for (const offset of [0, 1]) {
      if (!supported || slots < 2 * (width + offset)) continue;
      let sum = 0, valid = true;
      for (let index = 0; index < width; index++) {
        const a = indexed.get(offset + index), b = indexed.get(slots - offset - width + index);
        if (a === undefined || b === undefined) {valid = false; break;}
        sum += b - a;
      }
      if (valid) windows.push({width, offset, delta: sum / (width * precision)});
    }
  }
  const reportedWindows = value.windows;
  if (!Array.isArray(reportedWindows) || reportedWindows.length !== windows.length || windows.some((window, index) => {
    const item = reportedWindows[index];
    return !record(item) || window.width !== item.width || window.offset !== item.offset ||
      !delta(item.delta) || Math.abs(window.delta - item.delta) > 0.000001;
  })) return null;
  const size = Math.floor(slots / 2);
  const early: number[] = [], late: number[] = [];
  for (const [index, observation] of indexed) {
    if (index < size) early.push(observation);
    if (index >= slots - size) late.push(observation);
  }
  const used = [early.length, late.length];
  const halves = value.halves;
  const canSegment = supported && used.every(n => n >= 7 && n * 5 >= size * 4);
  if (canSegment ? (!record(halves) || halves.slots !== size || halves.middle_omitted !== Boolean(slots % 2) ||
    !Array.isArray(halves.used) || halves.used.length !== 2 || halves.used.some((n, i) => n !== used[i]) ||
    !delta(halves.mean_delta) || !delta(halves.median_delta) || !delta(halves.without_max_delta)) : halves !== null) return null;
  const movement = value.movement;
  const maxPairs = Math.max(0, slots - 1), maxTriples = Math.max(0, slots - 2);
  if (supported ? (!record(movement) || !count(movement.pairs, 0, maxPairs) || !count(movement.triples, 0, maxTriples) ||
    !count(movement.large_steps, 0, movement.pairs) || !count(movement.reversals, 0, movement.triples) ||
    !count(movement.peaks, 0, movement.reversals) ||
    (movement.pairs === 0 ? movement.median_step !== null : !delta(movement.median_step) || movement.median_step < 0))
    : movement !== null) return null;
  const typedHalves = halves as Halves | null, typedMovement = movement as Movement | null;
  if (typedHalves) {
    const meanChange = mean(late) - mean(early);
    const higher = meanChange > 0 ? late : early;
    const trimmed = meanChange - Math.sign(meanChange) * (Math.max(...higher) - mean(higher)) / (higher.length - 1);
    if (!near(typedHalves.mean_delta, meanChange / precision) ||
        !near(typedHalves.median_delta, (median(late) - median(early)) / precision) ||
        !near(typedHalves.without_max_delta, trimmed / precision)) return null;
  }
  if (typedMovement) {
    const changes: number[] = [];
    let triples = 0, reversals = 0, peaks = 0;
    for (const [index, a] of indexed) {
      const b = indexed.get(index + 1), c = indexed.get(index + 2);
      if (b === undefined) continue;
      const first = b - a;
      changes.push(Math.abs(first));
      if (c === undefined) continue;
      triples++;
      if (first * (c - b) >= 0 || Math.min(Math.abs(first), Math.abs(c - b)) < 10 * precision) continue;
      reversals++;
      if (first > 0 && Math.abs(c - a) <= 5 * precision) peaks++;
    }
    if (typedMovement.pairs !== changes.length || typedMovement.large_steps !== changes.filter(n => n >= 10 * precision).length ||
        typedMovement.triples !== triples || typedMovement.reversals !== reversals || typedMovement.peaks !== peaks ||
        typedMovement.median_step !== (changes.length ? median(changes) / precision : null)) return null;
  }
  const directions = new Set([...windows.map(window => band(window.delta)),
    ...(typedHalves ? [typedHalves.mean_delta, typedHalves.median_delta, typedHalves.without_max_delta].map(band) : [])]);
  const status = !typedHalves || new Set(windows.map(window => window.width)).size !== 3 ? 'insufficient'
    : directions.size > 1 ? 'sensitive' : directions.has(1) ? 'consistent_up'
    : directions.has(-1) ? 'consistent_down' : 'below_threshold';
  if (value.status !== status) return null;
  const allowed: Test[] = [];
  if (typedHalves && windows.length) allowed.push('compare_blocks');
  if (typedHalves && typedMovement?.peaks) allowed.push('exclude_peak');
  if (typedHalves && typedMovement?.reversals) allowed.push('compare_reversals');
  if (supported && slots >= 14 && coverage.usable !== slots && windows.length) allowed.push('recover_coverage');
  const reportedAllowed = value.allowed;
  if (!Array.isArray(reportedAllowed) || reportedAllowed.length !== allowed.length ||
      allowed.some((test, index) => reportedAllowed[index] !== test) ||
      (allowed.length ? !method(value.baseline) || !allowed.includes(value.baseline) : value.baseline !== null)) return null;
  const plan = value.plan === null ? null : projectSynthesis(value.plan, allowed);
  if (value.plan !== null && (!plan || allowed.length < 2 || value.status === 'insufficient')) return null;
  return {first, last, status: value.status as RobustnessReport['status'], coverage, windows, halves: typedHalves,
    movement: typedMovement, allowed, baseline: value.baseline as Test | null, plan};
}

export function evidenceFor(test: Test) {
  return methods[test];
}
