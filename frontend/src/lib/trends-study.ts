import type {TrendPoint} from './trends-research';
export const modes = ['series', 'comparison', 'geography', 'top_queries', 'rising_queries', 'top_topics', 'rising_topics',
  'historical_daily_interest', 'historical_trending_searches'] as const;
export type TrendsMode = typeof modes[number];
export type StudyGeography = 'TR' | 'US' | 'GB';
export type StudyProperty = 'web' | 'images' | 'news' | 'froogle' | 'youtube';
export type TrendsStudyScope = {
  source: 'trends_simulation'; mode: TrendsMode; terms: string[];
  geography: StudyGeography | null; start_month: string | null; end_month: string | null; day: string | null;
  property: StudyProperty | null; category: string | null;
};
export type TrendsStudyResult = {
  source: 'fictional_trends_study'; version: 'trends_study_fixture_v1'; method: string | null;
} & ({measurement: 'fictional_index'; cadence: 'daily' | 'monthly'; points: TrendPoint[]}
  | {measurement: 'fictional_index' | 'fictional_rank' | 'fictional_growth';
    rows: ({key: string; status: 'value'; value: number} | {key: string; status: 'breakout'; value: null})[]});

export const graphMode = (mode: TrendsMode) => mode === 'series' || mode === 'historical_daily_interest';
export const followUpMode: Record<TrendsMode, TrendsMode> = {
  series: 'top_queries', comparison: 'series', geography: 'series', top_queries: 'rising_queries',
  rising_queries: 'top_queries', top_topics: 'rising_topics', rising_topics: 'top_topics',
  historical_daily_interest: 'series', historical_trending_searches: 'historical_daily_interest',
};

const patterns: Partial<Record<TrendsMode, RegExp>> = {
  series: /search interest|over time|arama ilgisi|zaman icinde/,
  comparison: /compar|versus|karsilastir/,
  geography: /by region|regional|geograph|bolgelere gore|cografi/,
  top_queries: /related (?:queries|searches)|iliskili (?:aramalar|sorgular)|top queries/,
  rising_queries: /rising (?:queries|searches)|yukselen (?:aramalar|sorgular)/,
  top_topics: /related topics|top topics|iliskili konular|one cikan konular/,
  rising_topics: /rising topics|yukselen konular/,
  historical_daily_interest: /daily (?:search )?interest|gunluk arama ilgisi/,
  historical_trending_searches: /daily (?:trending|top) searches|gunluk trend aramalari|gunun en cok aranan/,
};

function normalizeQuestion(value: string) {
  return value.toLocaleLowerCase('tr').normalize('NFKD').replace(/\p{M}/gu, '').replaceAll('ı', 'i');
}

export function readTrendsQuestion(input: string) {
  const query = input.trim();
  const normalized = normalizeQuestion(query);
  const matched = modes.filter(mode => patterns[mode]?.test(normalized));
  const explicitHistory = /over time|across time|zaman icinde|nasil degisti|how did.*chang/.test(normalized);
  const otherSpecific = matched.includes('geography') || matched.includes('comparison');
  const intents = matched.filter(mode => mode !== 'series' ||
    (!matched.includes('historical_daily_interest') && (explicitHistory || !otherSpecific)));
  const quoted = Array.from(query.matchAll(/["“]([^"”]+)["”]/gu), part => part[1].trim()).slice(0, 2);
  const knownTerm = /yapay zeka/.test(normalized) ? 'yapay zekâ'
    : /artificial intelligence/.test(normalized) ? 'artificial intelligence' : null;
  const blocked = /public opinion|lived experience|emotion|why did|kamuoyu|deneyim|duygu|neden/.test(normalized);
  const plain = intents.length === 0 && !blocked && /^(?:[\p{L}\p{N}][\p{L}\p{N}\p{M} ’'-]{1,48}|\/(?:m|g)\/[a-z0-9_]{1,40})$/u.test(query)
    && query.split(/\s+/).length <= 4;
  const geography: StudyGeography | null = /turkiye|turkey|türkiye/.test(normalized) ? 'TR'
    : /united states|amerika birlesik/.test(normalized) ? 'US'
    : /united kingdom|birlesik krallik/.test(normalized) ? 'GB' : null;
  const months = [...query.matchAll(/(?<![\d-])\d{4}-(?:0[1-9]|1[0-2])(?![\d-])/g)].map(item => item[0]);
  const day = query.match(/(?<!\d)\d{4}-(?:0[1-9]|1[0-2])-\d{2}(?!\d)/)?.[0] ?? '';
  return {intents: intents.length ? intents : plain ? ['series' as const] : [],
    terms: quoted.length ? quoted : knownTerm ? [knownTerm] : plain ? [query] : [],
    geography, start: months[0] ?? '', end: months.length === 2 ? months[1] : '', day,
    unsupported: blocked || (!intents.length && !plain) || months.length > 2};
}
