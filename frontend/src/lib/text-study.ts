import en from '../../messages/text-study-en.json';
import tr from '../../messages/text-study-tr.json';

export const textCopy = {en, tr};
export type TextCopy = typeof en;
export const maxTextFile = 720 * 1024;
export const policies = ['owner_authored', 'cc0_reviewed', 'cc_by_4_reviewed', 'fictional', 'civil_pilot'] as const;
export const kinds = ['all', 'post', 'comment', 'document'] as const;
export type TextScope = {
  source: 'text'; policy: typeof policies[number]; reference: string; review: string; attested: true;
  language: 'en' | 'tr'; question: 'terms' | 'topics'; content: typeof kinds[number];
  sha256: string; start: string | null; end: string | null;
};
export type TextMetadata = {
  counts: Record<'records' | 'excluded_scope' | 'missing' | 'sensitive' | 'unusable' | 'duplicates' | 'eligible', number>;
  kinds: Partial<Record<Exclude<TextScope['content'], 'all'>, number>>;
  languages: Partial<Record<'en' | 'tr' | 'und', number>>;
  dated: number; first: string | null; last: string | null;
  eligible_dated: number; eligible_first: string | null; eligible_last: string | null;
};
export type CivilProvenance = {
  fixture?: boolean;
  version: string; upstream: string; license: string; artifact: string; revision: string; archive_sha256: string;
  sample_sha256: string; seed: number; examined: number; eligible: number; excluded: Record<string, number>;
  buffered: number; sample_limit: number; selected: number; near_duplicate_skips: number; diversity_skips: number;
  articles: number; publications: number; selected_by_year: Record<string, number>;
  publication_limit: number; article_limit: number; first: string; last: string;
};
export type CivilDescriptor = {reference: string; review: string; provenance: CivilProvenance};
export type TextPreview = {scope: TextScope; metadata: TextMetadata; civil?: CivilProvenance};
type Terms = {denominator: number; alternative_denominator: number; items: {term: string; documents: number; alternative: number | null}[]};
type Topics = {status: 'exploratory'; modeled: number; groups: {documents: number; terms: string[]; pair_support: number | null}[];
  unassigned: number; agreement: {ari: number | null; common_assigned: number} | null;
  initialization: {seed: number; ari: number | null; common_assigned: number; iteration_limit: boolean}[];
  iteration_limit: boolean; seed: number; k: number}
  | {status: 'too_few_documents' | 'too_few_features' | 'small_groups'; modeled?: number};
export type TextResult = TextPreview & {version: 'local_text_study_v1'; fictional: boolean;
  status: 'completed' | 'insufficient'; findings: Terms | Topics; evidence: {coverage: 'TEXT-01'; analysis: 'TEXT-02'}};

export const interpolate = (value: string, slots: Record<string, string | number>) =>
  value.replace(/\{(\w+)\}/g, (_, key: string) => String(slots[key]));

export function sameTextScope(left: TextScope, right: TextScope) {
  return Object.keys(left).length === Object.keys(right).length &&
    Object.entries(left).every(([key, value]) => right[key as keyof TextScope] === value);
}
