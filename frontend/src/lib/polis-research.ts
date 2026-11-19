import {polisRevision, polisSource, projectEvidencePackage, type EvidencePackage} from './research-interpretation.ts';

export const polisDates = {first: '2019-08-04', last: '2019-09-22'};
export const polisLicense = 'https://creativecommons.org/licenses/by/4.0/';
export const polisCaseStudy = 'https://compdemocracy.org/case-studies/2019-scoop-hivemind-biodiversity';
export type PolisSource = 'polis' | 'polis_fixture';
export function isPolisSource(source: unknown): source is PolisSource { return source === 'polis' || source === 'polis_fixture'; }

type Statement = {id: number; published_at: string; text: string; vote_status: 'verified' | 'small_sample' | 'unverified';
  counts: {agree: number; disagree: number; pass: number; responses: number} | null};
export type PolisResult = {scope: {source: PolisSource; mode: 'topic' | 'event'; query: string; start_date: string; end_date: string};
  polis_document: {fictional: boolean; examined: number; eligible: number; respondents: number; selected: Statement[];
    geography: 'UNKNOWN'; source: string | null; revision: string | null; license: string | null}; evidence_package?: EvidencePackage};

const object = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const count = (value: unknown, max: number): value is number => typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= max;
function day(value: unknown): value is string {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const stamp = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(+stamp) && stamp.toISOString().slice(0, 10) === value;
}

export function projectPolisResult(value: unknown): PolisResult | null {
  if (!object(value) || !object(value.scope) || !object(value.polis_document)) return null;
  const {source, mode, query, start_date, end_date} = value.scope;
  if (!isPolisSource(source) || mode !== 'topic' && mode !== 'event' || typeof query !== 'string' || query.length < 2 || query.length > 120 ||
      (source === 'polis' && query.toLowerCase() !== 'pest control') || !day(start_date) || !day(end_date) ||
      start_date < polisDates.first || end_date > polisDates.last || start_date > end_date) return null;
  const doc = value.polis_document;
  const fictional = source === 'polis_fixture';
  if (doc.fictional !== fictional || doc.geography !== 'UNKNOWN' || doc.source !== (fictional ? null : polisSource) ||
      doc.revision !== (fictional ? null : polisRevision) || doc.license !== (fictional ? null : polisLicense) ||
      !count(doc.examined, 500) || !count(doc.eligible, doc.examined) || !count(doc.respondents, 1500) ||
      !Array.isArray(doc.selected) || doc.selected.length !== Math.min(25, doc.eligible)) return null;
  const selected: Statement[] = [];
  for (const row of doc.selected) {
    if (!object(row) || !count(row.id, 999999999) || selected.some(item => item.id === row.id) ||
        !fictional && row.id !== 91 && row.id !== 92 || typeof row.text !== 'string' || row.text.length < 1 || row.text.length > 600 ||
        /[<>@\u202a-\u202e\u2066-\u2069]|https?:\/\/|www\./iu.test(row.text) ||
        typeof row.published_at !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?\+00:00$/.test(row.published_at) ||
        !day(row.published_at.slice(0, 10)) || !Number.isFinite(Date.parse(row.published_at)) ||
        row.published_at.slice(0, 10) < start_date || row.published_at.slice(0, 10) > end_date ||
        row.vote_status !== 'verified' && row.vote_status !== 'small_sample' && row.vote_status !== 'unverified') return null;
    let counts: Statement['counts'] = null;
    if (row.vote_status === 'verified') {
      if (!object(row.counts)) return null;
      const {agree, disagree, pass, responses} = row.counts;
      if (!count(responses, doc.respondents) || responses < 5 || !count(agree, responses) || !count(disagree, responses) ||
          !count(pass, responses) || agree + disagree + pass !== responses) return null;
      counts = {agree, disagree, pass, responses};
    } else if (row.counts !== null) return null;
    selected.push({id: row.id, published_at: row.published_at, text: row.text, counts, vote_status: row.vote_status});
  }
  if (doc.respondents > selected.reduce((sum, row) => sum + (row.counts?.responses ?? 0), 0)) return null;
  const projected: PolisResult = {scope: {source, mode, query, start_date, end_date}, polis_document: {fictional, examined: doc.examined,
    eligible: doc.eligible, respondents: doc.respondents, selected, geography: 'UNKNOWN', source: fictional ? null : polisSource,
    revision: fictional ? null : polisRevision, license: fictional ? null : polisLicense}};
  if (value.evidence_package !== undefined) {
    const evidence = projectEvidencePackage(value.evidence_package);
    const records = selected.filter(row => row.counts).slice(0, 2);
    const voteFacts = evidence?.facts.filter(fact => fact.metric === 'polis_votes');
    const totals = {examined: doc.examined, eligible: doc.eligible, selected: selected.length, respondents: doc.respondents};
    if (!evidence || evidence.scope.family !== 'opinion_votes' || Object.entries(projected.scope).some(([key, entry]) =>
      evidence.scope[key as keyof PolisResult['scope']] !== entry) ||
      Object.entries(totals).some(([key, count]) => evidence.facts[0].values[key] !== count) ||
      voteFacts?.length !== records.length || voteFacts.some((fact, index) =>
        fact.values.statement !== records[index].id || Object.entries(records[index].counts!).some(([key, count]) => fact.values[key] !== count))) return null;
    projected.evidence_package = evidence;
  }
  return projected;
}
