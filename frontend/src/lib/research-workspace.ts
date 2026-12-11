import en from '../../messages/workspace-en.json' with {type: 'json'};
import tr from '../../messages/workspace-tr.json' with {type: 'json'};
import type {TrendsExport} from './trends-csv';
import type {TextScope, TextResult} from './text-study';
import type {TrendsStudyScope, TrendsStudyResult} from './trends-study';
import type {WikiPageviewScope, WikiPageviewResult, WikiComparison} from './wiki-pageviews';
import type {SeriesAnalysis, SeriesDecision} from './series-analysis';
import type {CrossResult, CrossScope} from './cross-study';
import type {ExploreReferenceKind} from './trends-csv';
import type {LiveTrendsResult, LiveTrendsScope, WikiTrendsResult, WikiTrendsScope} from './trends-live';
import type {LiveCompareResult, LiveCompareScope} from './live-compare';
import type {DiscourseScope, HissiyatProfile, LiveDiscourseResult} from './live-discourse';
import type {NlpTelemetry} from './nlp-telemetry';
import type {TextLabResult, TextLabScope} from './text-lab';
import type {Unified360Result, Unified360Scope} from './unified-360';
import type {PeakLag} from './series-analysis';

export const workspaceCopy = {en, tr};
export type WorkspaceCopy = typeof tr;
export type WorkspaceSource = DraftScope['source'];
export type HistoryMeta = {
  custom_title: string | null;
  note: string | null;
  tags: string[];
  pinned: boolean;
};
export type ComparePeak = {
  label: string;
  value: number | null;
  date: string | null;
  unit: string;
};
export type CompareSummary = {
  kind: string;
  date_start: string | null;
  date_end: string | null;
  language: 'tr' | 'en' | null;
  geo: string | null;
  primary_peak: ComparePeak | null;
  secondary_peak: ComparePeak | null;
  edit_activity: {total_edits: number; peak_day: string | null; peak_edits: number; peak_ratio: number} | null;
  anomaly_count: number;
  peak_lag: PeakLag | null;
  discourse_sample: number | null;
  hissiyat_profile: HissiyatProfile | null;
  nlp_telemetry?: NlpTelemetry | null;
  top_themes: {label: string; size: number; share_percent: number; keywords: string[]}[];
};
export type ExploreDraft = {source: 'explore'; url: string | null; term: string; start: string; end: string; regions: string[]; sha256: string;
  question?: string | null; geography_source?: 'file' | 'owner_confirmed'; reference_kind?: ExploreReferenceKind};
export type TrendsDraft = LiveTrendsScope;
export type WikiTrendsDraft = WikiTrendsScope;
export type RelatedDraft = {source: 'trends_related'; term: string};
export type SimulationDraft = {source: 'simulation'; term: string; content: 'mixed' | 'posts' | 'comments'; mode: 'topic' | 'event'};
export type DraftScope =
  | ExploreDraft | TrendsDraft | WikiTrendsDraft | SimulationDraft | TextScope | TextLabScope
  | TrendsStudyScope | RelatedDraft | WikiPageviewScope | CrossScope | DiscourseScope | Unified360Scope | LiveCompareScope;
export type Draft = {id: string; source: WorkspaceSource; version: number; scope: DraftScope | null; expires_at: string; access: string; fictional: boolean};
export type RunState = keyof WorkspaceCopy['states'];
export type RunItem = {
  id: string; source: WorkspaceSource; status: RunState; created_at: string; expires_at: string;
  term: string; fictional?: boolean; saved_at?: string; meta?: HistoryMeta; language?: 'tr' | 'en' | null;
  compare_summary?: CompareSummary;
};
export type RelatedSummary = {
  source: 'google_trends_research' | 'fictional_trends_research';
  method: 'getTopQueries'; measurement: 'provider_ranked_queries' | 'provider_ranked_catalog_matches'; scope: 'term_only'; profile: string;
  term: string; reviewed_rows: number; cached?: boolean;
  matches: {query?: string; concept?: 'career_planning' | 'job_search' | 'career_training'; rank: number; value?: number}[];
};
type ApiSummary = {
  geography: string; cadence: 'daily' | 'weekly' | 'monthly' | 'yearly';
  first_period: string; last_period: string; direction: 'increased' | 'decreased' | 'unchanged' | 'insufficient';
  nonzero: number; ambiguous_zero: number; missing: number; suppressed: number; peak_period: string | null; peak_ties: number;
};
type LegacyTrendsResultData = {
  source: 'google_trends_research' | 'fictional_trends_research';
  term: string; requested_geography: string; start_month: string; end_month: string;
  measurement: 'consistently_scaled_search_interest'; summary: ApiSummary;
};
type RunResult = {kind: 'explore'; data: Omit<TrendsExport, 'source' | 'measurement'>}
  | {kind: 'simulation'; data: unknown}
  | {kind: 'text'; data: TextResult}
  | {kind: 'trends_simulation'; data: TrendsStudyResult}
  | {kind: 'trends_related'; data: RelatedSummary}
  | {kind: 'wiki_pageviews'; data: WikiPageviewResult}
  | {kind: 'wiki_comparison'; data: WikiComparison}
  | {kind: 'wiki_explore'; data: CrossResult}
  | {kind: 'wiki_trends'; data: WikiTrendsResult}
  | {kind: 'discourse'; data: LiveDiscourseResult}
  | {kind: 'text_lab'; data: TextLabResult}
  | {kind: 'unified_360'; data: Unified360Result}
  | {kind: 'compare_live'; data: LiveCompareResult}
  | {kind: 'trends'; profile: string; data: LiveTrendsResult | LegacyTrendsResultData};
export type Run = Omit<RunItem, 'term'> & {draft_id: string; version: number; scope: DraftScope; code?: string; result?: RunResult;
  evidence?: unknown[]; analysis?: SeriesAnalysis; series_interpretation?: SeriesDecision; history_error?: string};

export class WorkspaceError extends Error {}

export function mapHttpFailureCode(status: number, bodyCode?: unknown): string {
  if (typeof bodyCode === 'string' && bodyCode.length > 0) return bodyCode;
  if (status === 504 || status === 408) return 'upstream_timeout';
  if (status >= 500) return 'upstream_error';
  return 'invalid_response';
}

export function mapFetchExceptionCode(error: unknown): string {
  const errObj = error as {name?: string; code?: string; cause?: {code?: string}} | null;
  const name = errObj?.name ?? '';
  const code = errObj?.cause?.code ?? errObj?.code ?? '';
  if (name === 'TimeoutError' || name === 'AbortError' || code === 'ETIMEDOUT') {
    return 'upstream_timeout';
  }
  return 'backend_unavailable';
}

export async function workspaceRequest<T>(path: string, options?: {method: string; data?: unknown; signal?: AbortSignal}): Promise<T> {
  try {
    const response = await fetch('/api/research/' + path, {
      method: options?.method ?? 'GET',
      headers: options?.data ? {'Content-Type': 'application/json'} : undefined,
      body: options?.data ? JSON.stringify(options.data) : undefined,
      signal: options?.signal ?? AbortSignal.timeout(15000),
      redirect: 'error',
      cache: 'no-store',
    });
    const data = await response.json().catch(() => null);
    if (!response.ok) throw new WorkspaceError(mapHttpFailureCode(response.status, data?.code));
    if (data === null) throw new WorkspaceError('invalid_response');
    return data as T;
  } catch (error) {
    if (error instanceof WorkspaceError) throw error;
    throw new WorkspaceError(mapFetchExceptionCode(error));
  }
}

export function workspaceMessage(copy: WorkspaceCopy, code: string) {
  if (code === 'pending_live_acceptance') return copy.pending;
  if (code === 'not_found') return copy.missing;
  return Object.hasOwn(copy.errors, code) ? copy.errors[code as keyof WorkspaceCopy['errors']] : copy.errors.invalid_input;
}
