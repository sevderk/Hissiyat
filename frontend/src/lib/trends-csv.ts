import {type TrendPoint, cadences} from './trends-research.ts';
import {isExploreCountry} from './explore-geography.ts';

export const maxTrendsCsvBytes = 256 * 1024;
type Cadence = typeof cadences[number] | 'subdaily';
type ExportScope = {term: string; start: string; end: string; regions: string[]; url: string | null};
export type ExploreImportScope = ExportScope & {
  reference_kind: 'original' | 'relative' | 'csv_only';
  geography_source: 'file' | 'owner_confirmed';
};
export type ExploreReferenceKind = ExploreImportScope['reference_kind'] | 'reconstructed';
export type TrendsExport = ExportScope & {
  source: 'google_trends_website_csv';
  measurement: 'request_relative_0_to_100';
  interval: Cadence;
  series: {region: string; points: TrendPoint[]}[];
};

export class TrendsCsvError extends Error {
  readonly code: 'link' | 'scope' | 'file' | 'encoding' | 'format' | 'structure' | 'metadata' |
    'periods' | 'values' | 'size' | 'parser' | 'term_mismatch' | 'geography_mismatch' |
    'date_mismatch' | 'geography_required' | 'link_encoding';

  constructor(code: TrendsCsvError['code']) {
    super(code);
    this.code = code;
  }
}

const layouts = [
  {category: 'Category: All categories', periods: {Day: 'daily', Week: 'weekly', Month: 'monthly', Year: 'yearly'},
    names: new Intl.DisplayNames('en-US', {type: 'region', fallback: 'none'}), worldwide: 'Worldwide'},
  {category: 'Kategori: Tüm kategoriler', periods: {Gün: 'daily', Hafta: 'weekly', Ay: 'monthly', Yıl: 'yearly'},
    names: new Intl.DisplayNames('tr', {type: 'region', fallback: 'none'}), worldwide: 'Dünya geneli'},
] as const satisfies {category: string; periods: Record<string, Cadence>; names: Intl.DisplayNames; worldwide: string}[];
const allowedParams = new Set(['date', 'geo', 'q', 'hl', 'cat', 'gprop']);

function canonicalDate(value: string): string | null {
  if (!/^(?!0000)\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const parsed = new Date(value + 'T00:00:00Z');
  return Number.isFinite(+parsed) && parsed.toISOString().slice(0, 10) === value ? value : null;
}

function validTerm(term: string) {
  return term.trim() === term && Array.from(term).length <= 120 &&
    /^[\p{L}\p{M}\p{N}][\p{L}\p{M}\p{N}'’ -]+$/u.test(term);
}

function linkFields(input: string) {
  let url: URL;
  try {
    if (input.length > 2048) throw new Error();
    url = new URL(input);
  } catch {
    throw new TrendsCsvError('link');
  }
  if (url.origin !== 'https://trends.google.com' || !['/trends/explore', '/explore'].includes(url.pathname) ||
      url.username || url.password || url.hash ||
      [...url.searchParams.keys()].some(key => !allowedParams.has(key) || url.searchParams.getAll(key).length !== 1)) {
    throw new TrendsCsvError('link');
  }
  const params = url.searchParams;
  if ((params.get('cat') ?? '0') !== '0' || (params.get('gprop') ?? '') !== '' ||
      !/^[a-z]{2,3}(?:-[a-zA-Z0-9]{2,8}){0,3}$/.test(params.get('hl') ?? 'en')) throw new TrendsCsvError('scope');

  const query = params.get('q') ?? '';
  if (/%[0-9a-f]{2}/i.test(query)) throw new TrendsCsvError('link_encoding');
  const terms = query.normalize('NFC').split(',');
  const term = terms[0];
  if (terms.length > 2 || terms.some(other => other !== term) || !validTerm(term)) throw new TrendsCsvError('scope');

  const regions = (params.get('geo') ?? '').split(',').map(code => code || 'worldwide');
  if (regions.length !== terms.length || new Set(regions).size !== regions.length ||
      regions.some(code => !isExploreCountry(code) && !(regions.length === 1 && code === 'worldwide'))) throw new TrendsCsvError('scope');

  return {term, regions, dates: (params.get('date') ?? '').split(','), url: url.href};
}

export function readExploreLink(input: string, today = new Date().toISOString().slice(0, 10)): ExportScope & {url: string} {
  const {term, regions, dates, url} = linkFields(input);
  const [start, end, ...extra] = dates[0].split(' ');
  if ((dates.length !== 1 && dates.length !== regions.length) || dates.some(range => range !== dates[0]) ||
      extra.length || !canonicalDate(start) || !canonicalDate(end) || start < '2004-01-01' || end > today ||
      end < start) throw new TrendsCsvError('scope');
  return {term, start, end, regions, url};
}

export function buildExploreLink({term, start, end, region, language}: {
  term: string; start: string; end: string; region: string; language?: 'tr' | 'en';
}, today?: string): string {
  const url = new URL('https://trends.google.com/trends/explore');
  url.searchParams.set('q', term.normalize('NFC'));
  url.searchParams.set('date', `${start} ${end}`);
  url.searchParams.set('geo', region === 'worldwide' ? '' : region);
  if (language) url.searchParams.set('hl', language);
  return readExploreLink(url.href, today).url;
}

function readRow(line: string): string[] {
  const row = [];
  let remaining = line;
  while (true) {
    const cell = /^(?:"((?:[^"]|"")*)"|([^",]*))(,|$)/.exec(remaining);
    if (!cell) throw new TrendsCsvError('format');
    row.push(cell[1]?.replaceAll('""', '"') ?? cell[2]);
    if (!cell[3]) return row;
    if (row.length === 3) throw new TrendsCsvError('format');
    remaining = remaining.slice(cell[0].length);
  }
}

function periodStart(value: string, interval: Cadence) {
  const expanded = interval === 'monthly' && /^\d{4}-\d{2}$/.test(value) ? value + '-01' :
    interval === 'yearly' && /^\d{4}$/.test(value) ? value + '-01-01' : value;
  if (!canonicalDate(expanded) || (interval === 'monthly' && !expanded.endsWith('-01')) ||
      (interval === 'yearly' && !expanded.endsWith('-01-01'))) throw new TrendsCsvError('periods');
  return expanded;
}

function nextPeriod(value: string, interval: Cadence) {
  const next = new Date(value + 'T00:00:00Z');
  if (interval === 'monthly') next.setUTCMonth(next.getUTCMonth() + 1);
  else if (interval === 'yearly') next.setUTCFullYear(next.getUTCFullYear() + 1);
  else next.setUTCDate(next.getUTCDate() + (interval === 'weekly' ? 7 : 1));
  return next.toISOString().slice(0, 10);
}

function minuteTimestamp(value: string, now: number) {
  const timestamp = Date.parse(value);
  if (!/^(?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$/.test(value) || !Number.isFinite(timestamp) ||
      new Date(timestamp).toISOString().replace('.000Z', 'Z') !== value || timestamp > now) {
    throw new TrendsCsvError('periods');
  }
  return timestamp;
}

function point(date: string, raw: string): TrendPoint {
  if (raw === '') return {date, value: null, status: 'missing'};
  if (raw === '<1') return {date, value: null, status: 'suppressed'};
  if (!/^(?:0|[1-9]\d{0,2})(?:\.\d{1,6})?$/.test(raw) || Number(raw) > 100) throw new TrendsCsvError('values');
  return {date, value: Number(raw), status: 'observed'};
}

type Layout = typeof layouts[number];
const countries = Array.from('ABCDEFGHIJKLMNOPQRSTUVWXYZ').flatMap(first =>
  Array.from('ABCDEFGHIJKLMNOPQRSTUVWXYZ', second => first + second)).filter(isExploreCountry);
const regionNames = new Map<Layout, Map<string, string>>();

function columnRegion(area: string, layout: Layout) {
  let names = regionNames.get(layout);
  if (!names) {
    names = new Map([[layout.worldwide, 'worldwide']]);
    for (const region of countries) {
      const name = layout.names.of(region)?.normalize('NFC');
      if (name) names.set(name, names.has(name) ? '' : region);
    }
    if (layout === layouts[0]) names.set('Turkey', 'TR');
    regionNames.set(layout, names);
  }
  return names.get(area);
}

export function decodeTrendsCsv(bytes: ArrayBuffer): string {
  try {
    return new TextDecoder('utf-8', {fatal: true}).decode(bytes);
  } catch {
    throw new TrendsCsvError('encoding');
  }
}

function readCsv(csv: string) {
  if (csv.length > maxTrendsCsvBytes || new TextEncoder().encode(csv).length > maxTrendsCsvBytes) throw new TrendsCsvError('size');
  if (/[\0\u202a-\u202e\u2066-\u2069]/.test(csv)) throw new TrendsCsvError('format');
  const lines = csv.replace(/^\uFEFF/, '').replace(/(?:\r?\n)+$/, '').split(/\r?\n/);
  const first = readRow(lines[0].normalize('NFC'));
  const timeHeader = first[0] === 'Time' && first.length === 2;
  const layout = layouts.find(item => first.length === 1 && item.category === first[0]);
  if (!timeHeader && !layout) throw new TrendsCsvError('structure');
  const headerIndex = timeHeader ? 0 : lines.findIndex((line, index) => index > 0 && line !== '');
  if (headerIndex < 0) throw new TrendsCsvError('structure');
  const [dateColumn, ...columns] = headerIndex === 0 ? first : readRow(lines[headerIndex].normalize('NFC'));
  const periods: Record<string, Cadence> = layout?.periods ?? {Time: 'daily'};
  if (!Object.hasOwn(periods, dateColumn) || !columns.length) throw new TrendsCsvError('structure');
  const terms: string[] = [];
  const regions: string[] | null = layout ? [] : null;
  for (const column of columns) {
    if (!layout) {
      terms.push(column);
      continue;
    }
    const match = /^(.+): \((.+)\)$/.exec(column);
    if (!match) throw new TrendsCsvError('metadata');
    const region = columnRegion(match[2], layout);
    if (!region) throw new TrendsCsvError('geography_mismatch');
    regions!.push(region);
    terms.push(match[1]);
  }
  const term = terms[0];
  if (!validTerm(term)) throw new TrendsCsvError('metadata');
  if (terms.some(other => other !== term)) throw new TrendsCsvError('term_mismatch');
  if (regions && (new Set(regions).size !== regions.length || (regions.length > 1 && regions.includes('worldwide')))) {
    throw new TrendsCsvError('geography_mismatch');
  }

  const rows = lines.slice(headerIndex + 1);
  if (rows.length < (timeHeader ? 2 : 1)) throw new TrendsCsvError('structure');
  if (rows.length > 2000) throw new TrendsCsvError('size');
  const interval = timeHeader && readRow(rows[0])[0].includes('T') ? 'subdaily' : periods[dateColumn];
  const points: TrendPoint[][] = columns.map(() => []);
  const now = Date.now();
  let previous = '';
  let previousTime: number | undefined;
  let stepMinutes: number | undefined;
  for (const row of rows) {
    const [dateText, ...values] = readRow(row);
    if (values.length !== columns.length) throw new TrendsCsvError('format');
    const date = interval === 'subdaily' ? dateText : periodStart(dateText, interval);
    if (interval === 'subdaily') {
      const time = minuteTimestamp(date, now);
      if (previousTime !== undefined) {
        const step = (time - previousTime) / 60_000;
        if (step <= 0 || step >= 1_440 || (stepMinutes !== undefined && stepMinutes !== step)) throw new TrendsCsvError('periods');
        stepMinutes = step;
      }
      previousTime = time;
    } else if (previous && nextPeriod(previous, interval) !== date) throw new TrendsCsvError('periods');
    values.forEach((value, index) => points[index].push(point(date, value)));
    previous = date;
  }
  return {term, regions, interval, start: points[0][0].date, end: previous, observations: rows.length,
    usable: points[0].filter(item => item.status === 'observed' && item.value !== 0).length, stepMinutes, points};
}

export function inspectTrendsCsv(csv: string) {
  const {term, regions, interval, start, end, observations, usable, stepMinutes} = readCsv(csv);
  return {term, regions, interval, start, end, observations, usable, ...(stepMinutes === undefined ? {} : {stepMinutes})};
}

export function importTrendsCsv(csv: string, scope: ExportScope, options?: {allowUnlabelledGeography?: boolean}): TrendsExport {
  return importParsedCsv(readCsv(csv), scope, options?.allowUnlabelledGeography === true);
}

function importParsedCsv({term, regions, interval, start, end, points}: ReturnType<typeof readCsv>, scope: ExportScope, allowUnlabelled: boolean): TrendsExport {
  if (term !== scope.term.normalize('NFC')) throw new TrendsCsvError('term_mismatch');
  if (regions ? regions.length !== scope.regions.length || regions.some((region, index) => region !== scope.regions[index])
    : scope.regions.length !== 1) throw new TrendsCsvError('geography_mismatch');
  if (!regions && !allowUnlabelled) throw new TrendsCsvError('geography_required');
  const beforeScope = interval === 'subdaily' ? start.slice(0, 10) < scope.start : nextPeriod(start, interval) <= scope.start;
  if (beforeScope || end.slice(0, 10) > scope.end) throw new TrendsCsvError('date_mismatch');
  const series = scope.regions.map((region, index) => ({region, points: points[index]}));
  return {...scope, source: 'google_trends_website_csv', measurement: 'request_relative_0_to_100', interval, series};
}

/** Match optional reference metadata locally. Rolling links cannot attest the exact export instant. */
export function resolveExploreImport(csv: string, {url, declaredRegion}: {url?: string | null; declaredRegion?: string}):
  {scope: ExploreImportScope; data: TrendsExport} {
  const parsed = readCsv(csv);
  const {term, interval} = parsed;
  const start = parsed.start.slice(0, 10);
  const end = parsed.end.slice(0, 10);
  if (start < '2004-01-01' || end > new Date().toISOString().slice(0, 10)) throw new TrendsCsvError('periods');
  if (!parsed.regions && (!declaredRegion || declaredRegion !== 'worldwide' && !isExploreCountry(declaredRegion))) {
    throw new TrendsCsvError('geography_required');
  }
  const regions = parsed.regions ?? [declaredRegion!];
  const geography_source = parsed.regions ? 'file' : 'owner_confirmed';
  const reference = url?.trim();
  let scope: ExploreImportScope = {term, start, end, regions, url: null, geography_source, reference_kind: 'csv_only'};
  if (reference) {
    const link = linkFields(reference);
    if (link.term !== term) throw new TrendsCsvError('term_mismatch');
    if (link.regions.join(',') !== regions.join(',')) throw new TrendsCsvError('geography_mismatch');
    const rolling = /^now (1|7)-d$/.exec(link.dates[0]);
    if (rolling && link.dates.every(date => date === link.dates[0]) && [1, regions.length].includes(link.dates.length)) {
      const span = Date.parse(parsed.end) - Date.parse(parsed.start);
      if (interval !== 'subdaily' && interval !== 'daily' || span > Number(rolling[1]) * 86_400_000) {
        throw new TrendsCsvError('date_mismatch');
      }
      scope = {...scope, url: link.url, reference_kind: 'relative'};
    } else {
      scope = {...readExploreLink(reference), geography_source, reference_kind: 'original'};
    }
  }
  return {scope, data: importParsedCsv(parsed, scope, !parsed.regions)};
}

export function summarizeInterest(points: TrendPoint[]) {
  const observed = points.flatMap(({date, value}) => value === null ? [] : [{date, value}]);
  const extreme = (value: number) => {
    const ties = observed.filter(point => point.value === value);
    return ties[0] ? {...ties[0], periods: ties.length} : null;
  };
  const first = observed[0];
  const last = observed.at(-1);
  return {
    observed: observed.length, missing: points.filter(point => point.status === 'missing').length,
    suppressed: points.filter(point => point.status === 'suppressed').length,
    peak: extreme(Math.max(...observed.map(point => point.value))),
    trough: extreme(Math.min(...observed.map(point => point.value))), first, last,
    change: first && last && first !== last ? Math.round((last.value - first.value) * 1e6) / 1e6 : null,
  };
}

export function compareInterest(data: TrendsExport) {
  const [left, right] = data.series;
  if (!right) return null;
  const comparison = {leftHigher: 0, rightHigher: 0, equal: 0, aligned: 0};
  left.points.forEach((point, index) => {
    const other = right.points[index];
    if (point.value === null || other.value === null) return;
    comparison.aligned++;
    if (point.value > other.value) comparison.leftHigher++;
    else if (point.value < other.value) comparison.rightHigher++;
    else comparison.equal++;
  });
  return comparison;
}
