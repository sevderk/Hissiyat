export type FactKind = 'observed' | 'exploratory' | 'insufficient';
export type EvidenceFact = {id: string; metric: string; unit: 'documents' | 'days' | 'score' | 'periods' | 'metadata' | 'interest_index' | 'responses'; kind: FactKind; values: Record<string, string | number | null>; denominator: number | null; method: string};
export type EvidenceScope = {
  source: string; family: 'discussion' | 'search_interest' | 'opinion_votes'; mode: 'topic' | 'event'; query: string;
  start_date: string; end_date: string; date_unit: 'day' | 'month'; geography: string;
  requested_geography: string | null; language_filter: string | null; content: string | null; analyzed_documents: number;
};
export type EvidencePackage = {
  package_id: string; version: 'research_evidence_v1'; created_at: string; scope: EvidenceScope; fictional: boolean;
  status: 'exploratory' | 'insufficient'; source_reference: string | null; facts: EvidenceFact[];
};
export type AIInterpretation = {
  package_id: string; model: 'hissiyat-qwen3-1.7b'; prompt_version: 'research_interpretation_v1' | 'research_interpretation_v2';
  verification: 'scope_ids_framing_and_numeric_text_checks' | 'evidence_bound_clause_allowlist';
  result: {language: 'tr' | 'en'; scope: EvidenceScope; status: 'exploratory' | 'insufficient'; overview: {evidence_id: string; text: string};
    findings: {evidence_id: string; kind: FactKind; interpretation: string}[];
    uncertainties: {evidence_id: string; text: string}[]; questions: {evidence_id: string; text: string}[];
    answer?: {evidence_id: string; text: string}[]};
};

const fields: Record<string, string[]> = {
  polis_coverage: ['examined', 'eligible', 'selected', 'respondents'],
  polis_votes: ['statement', 'agree', 'disagree', 'pass', 'responses'], polis_limits: [],
  sample: ['retrieved', 'selected', 'analyzed'], source_scope: ['max_items', 'retrieved_at', 'revision', 'examined', 'eligible'],
  coverage: ['first', 'last', 'active_days'], temporal_comparison: [], expression: ['label', 'matched', 'rules'],
  discussion_coverage: ['posts', 'comments', 'analyzed_posts', 'analyzed_comments'],
  no_expression_matches: ['matched'], expression_unavailable: [],
  topic_partition: ['group_1', 'group_2', 'group_3', 'terms_1', 'terms_2', 'terms_3', 'unassigned', 'assigned', 'groups_count', 'silhouette'],
  agreement: ['ari'], topic_validity: [], topics_unavailable: ['reason'], expression_validity: [], analysis_unavailable: [],
  search_summary: ['cadence', 'first_period', 'last_period', 'nonzero', 'ambiguous_zero', 'missing', 'suppressed', 'peak_period', 'peak_ties', 'direction'],
  search_unverified: [], search_limits: [], geography: ['geography'], context: [], generalization: [],
  csv_coverage: ['observations', 'observed', 'missing', 'suppressed', 'ambiguous_zero', 'first_period', 'last_period', 'interval'],
  csv_extremes: ['peak', 'peak_date', 'peak_ties', 'trough', 'trough_date', 'trough_ties'],
  csv_change: ['first', 'first_date', 'last', 'last_date', 'change'],
  csv_origin: ['sha256', 'attribution', 'measurement'], csv_limits: ['scale_min', 'scale_max'],
  historical_coverage: ['legacy', 'updated', 'shared', 'legacy_only', 'updated_only', 'long_documents'],
  historical_expressions: ['legacy', 'legacy_denominator', 'updated', 'updated_denominator', 'paired_legacy', 'paired_updated', 'paired_documents'],
  historical_clusters: ['legacy_ari', 'updated_ari', 'updated_nmf_silhouette', 'updated_minilm_silhouette'],
  historical_origin: ['examined', 'report_sha256', 'retrieved_at', 'query', 'license'], historical_limits: [],
};
export const polisRevision = '3be5785c3f5975d31f4578ee8bbf4426d45b7bf2';
export const polisSource = `https://github.com/compdemocracy/openData/tree/${polisRevision}/scoop-hivemind.biodiversity`;
function object(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
function text(value: unknown, max: number): value is string {
  return typeof value === 'string' && value.length <= max && !/[<>\x00-\x08]/.test(value);
}
function count(value: unknown, max: number): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= max;
}
function kind(value: unknown): value is FactKind {
  return value === 'observed' || value === 'exploratory' || value === 'insufficient';
}
function period(value: unknown, unit: unknown): value is string {
  if (typeof value !== 'string' || !(unit === 'month' ? /^\d{4}-\d{2}$/ : /^\d{4}-\d{2}-\d{2}$/).test(value)) return false;
  const day = unit === 'month' ? value + '-01' : value;
  const date = new Date(day + 'T00:00:00Z');
  return Number.isFinite(+date) && date.toISOString().slice(0, 10) === day;
}

export function projectEvidencePackage(value: unknown): EvidencePackage | null {
  if (!object(value) || !text(value.package_id, 32) || !/^[a-f0-9]{32}$/.test(value.package_id) ||
      value.version !== 'research_evidence_v1' || !text(value.created_at, 40) || !Number.isFinite(Date.parse(value.created_at)) ||
      typeof value.fictional !== 'boolean' || value.status !== 'exploratory' && value.status !== 'insufficient' ||
      !object(value.scope) || !Array.isArray(value.facts) || value.facts.length < 1 || value.facts.length > 24) return null;
  const s = value.scope;
  const csv = s.source === 'google_trends_csv';
  const polis = s.source === 'polis' || s.source === 'polis_fixture';
  if (!['fictional', 'bluesky', 'lemmy', 'lemmy_fixture', 'wikimedia', 'civil_comments', 'google_trends', 'google_trends_csv', 'polis', 'polis_fixture'].includes(String(s.source)) ||
      s.family !== (polis ? 'opinion_votes' : s.source === 'google_trends' || csv ? 'search_interest' : 'discussion') ||
      s.mode !== 'topic' && s.mode !== 'event' || !text(s.query, 120) || s.query.length < 2 ||
      s.date_unit !== (s.source === 'google_trends' ? 'month' : 'day') || !period(s.start_date, s.date_unit) ||
      !period(s.end_date, s.date_unit) || s.start_date > s.end_date || !['UNKNOWN', 'TR', 'US', 'GB', ...(csv ? ['worldwide'] : [])].includes(String(s.geography)) ||
      s.requested_geography !== null && !['TR', 'US', 'GB', ...(csv ? ['worldwide'] : [])].includes(String(s.requested_geography)) ||
      s.language_filter !== null && s.language_filter !== 'en' && s.language_filter !== 'tr' ||
      s.content !== null && !['posts', 'comments', 'mixed'].includes(String(s.content)) || !count(s.analyzed_documents, 100) ||
      s.family !== 'search_interest' && s.geography !== 'UNKNOWN' || (s.source === 'fictional' || s.source === 'lemmy_fixture') && !value.fictional) return null;
  const sources = ['https://trends.googleapis.com', 'https://en.wikipedia.org/wiki/Talk:USB_flash_drive',
    'https://huggingface.co/datasets/google/jigsaw_unintended_bias'];
  if (csv) {
    try {
      if (typeof value.source_reference !== 'string') return null;
      const url = new URL(value.source_reference);
      const params = url.searchParams;
      if (url.origin !== 'https://trends.google.com' || url.pathname !== '/trends/explore' || url.username || url.password || url.hash ||
          [...params.keys()].some(key => !['date', 'geo', 'q', 'hl', 'cat', 'gprop'].includes(key) || params.getAll(key).length !== 1) ||
          (params.get('q') ?? '').split(',').some(term => term !== s.query) ||
          (params.get('date') ?? '').split(',').some(range => range !== `${s.start_date} ${s.end_date}`) ||
          !(params.get('geo') ?? '').split(',').map(code => code || 'worldwide').includes(String(s.geography)) ||
          s.requested_geography !== s.geography || value.fictional) return null;
    } catch {return null;}
  } else if (polis) {
    if (value.fictional !== (s.source === 'polis_fixture') || value.source_reference !== (value.fictional ? null : polisSource) ||
        s.analyzed_documents !== 0 || s.content !== null || s.requested_geography !== null || s.language_filter !== null) return null;
  } else if (value.source_reference !== null && !sources.includes(String(value.source_reference))) return null;
  const facts: EvidenceFact[] = [];
  for (const item of value.facts) {
    if (!object(item) || !text(item.id, 3) || !/^E[0-9]{2}$/.test(item.id) || facts.some(fact => fact.id === item.id) ||
        !text(item.metric, 40) || !Object.hasOwn(fields, item.metric) || !kind(item.kind) ||
        !['documents', 'days', 'score', 'periods', 'metadata', 'interest_index', 'responses'].includes(String(item.unit)) ||
        !text(item.method, 100) || !/^[a-z0-9_]+$/.test(item.method) || !object(item.values) ||
        item.denominator !== null && !count(item.denominator, item.unit === 'periods' ? 2000 : item.unit === 'responses' ? 1500 : 100)) return null;
    const values: EvidenceFact['values'] = {};
    for (const [key, entry] of Object.entries(item.values)) {
      if (!fields[item.metric].includes(key) || entry !== null &&
          !(typeof entry === 'number' && Number.isFinite(entry) && Math.abs(entry) <= 1000000) &&
          !(text(entry, 160) && !/[<>@]|https?:\/\//i.test(entry))) return null;
      values[key] = entry as string | number | null;
    }
    const required = fields[item.metric].filter(key => item.metric !== 'topic_partition' || key !== 'group_3' && key !== 'terms_3');
    if (required.some(key => !Object.hasOwn(values, key))) return null;
    facts.push({id: item.id, metric: item.metric, unit: item.unit as EvidenceFact['unit'], kind: item.kind,
      values, denominator: item.denominator as number | null, method: item.method});
  }
  const scope = Object.fromEntries(['source', 'family', 'mode', 'query', 'start_date', 'end_date', 'date_unit', 'geography',
    'requested_geography', 'language_filter', 'content', 'analyzed_documents'].map(key => [key, s[key]])) as EvidenceScope;
  const sample = facts.find(fact => fact.metric === 'sample');
  if (scope.family === 'discussion' && (!sample || sample.values.analyzed !== scope.analyzed_documents ||
      !count(sample.values.selected, 100) || sample.denominator !== sample.values.selected)) return null;
  if (polis) {
    const coverage = facts[0];
    const votes = facts.filter(fact => fact.metric === 'polis_votes');
    if (coverage.metric !== 'polis_coverage' || coverage.kind !== 'observed' ||
        !count(coverage.values.examined, 500) || !count(coverage.values.eligible, coverage.values.examined) ||
        !count(coverage.values.selected, Math.min(25, coverage.values.eligible)) || !count(coverage.values.respondents, 1500) ||
        facts.filter(fact => fact.metric === 'polis_limits' && fact.kind === 'insufficient').length !== 1 ||
        votes.length > 2 || value.status !== (votes.length ? 'exploratory' : 'insufficient') ||
        new Set(votes.map(fact => fact.values.statement)).size !== votes.length || votes.some(fact => {
          const {statement, agree, disagree, pass, responses} = fact.values;
          return fact.kind !== 'observed' || fact.unit !== 'responses' || !count(statement, 999999999) ||
            !count(responses, Number(coverage.values.respondents)) || responses < 5 || fact.denominator !== responses ||
            !count(agree, responses) || !count(disagree, responses) || !count(pass, responses) || agree + disagree + pass !== responses;
        })) return null;
  }
  return {package_id: value.package_id, version: value.version, created_at: value.created_at, scope,
    fictional: value.fictional, status: value.status, source_reference: value.source_reference as string | null, facts};
}

export function projectAIInterpretation(value: unknown, evidence: EvidencePackage, language: 'tr' | 'en'): AIInterpretation | null {
  if (!object(value) || value.package_id !== evidence.package_id || value.model !== 'hissiyat-qwen3-1.7b' || !object(value.result)) return null;
  const paragraph = value.prompt_version === 'research_interpretation_v2' && value.verification === 'evidence_bound_clause_allowlist';
  const legacy = value.prompt_version === 'research_interpretation_v1' && value.verification === 'scope_ids_framing_and_numeric_text_checks';
  if (!paragraph && !legacy) return null;
  const result = value.result;
  if (result.language !== language || result.status !== evidence.status || !object(result.scope) ||
      Object.entries(evidence.scope).some(([key, entry]) => (result.scope as Record<string, unknown>)[key] !== entry) ||
      !object(result.overview) || !text(result.overview.text, 200) || result.overview.text.length < 10 ||
      typeof result.overview.evidence_id !== 'string' || !evidence.facts.some(fact => fact.id === (result.overview as Record<string, unknown>).evidence_id) ||
      !Array.isArray(result.findings) || result.findings.length < 1 || result.findings.length > 3) return null;
  const findings: AIInterpretation['result']['findings'] = [];
  for (const item of result.findings) {
    if (!object(item) || !text(item.interpretation, 240) || item.interpretation.length < 10 ||
        !text(item.evidence_id, 3) || findings.some(finding => finding.evidence_id === item.evidence_id) ||
        !evidence.facts.some(fact => fact.id === item.evidence_id && fact.kind === item.kind)) return null;
    findings.push({evidence_id: item.evidence_id, kind: item.kind as FactKind, interpretation: item.interpretation});
  }
  function notes(input: unknown): AIInterpretation['result']['uncertainties'] | null {
    if (!Array.isArray(input) || input.length !== 1) return null;
    const item = input[0];
    return object(item) && text(item.text, 200) && item.text.length >= 10 && typeof item.evidence_id === 'string' &&
      evidence.facts.some(fact => fact.id === item.evidence_id && fact.kind === 'insufficient') ? [{evidence_id: item.evidence_id, text: item.text}] : null;
  }
  const uncertainties = notes(result.uncertainties);
  const questions = paragraph && Array.isArray(result.questions) && result.questions.length === 0 ? [] : notes(result.questions);
  if (!uncertainties || !questions || (paragraph ? questions.length !== 0 : !questions[0]?.text.endsWith('?'))) return null;
  const overview = {evidence_id: result.overview.evidence_id, text: result.overview.text};
  const answer: NonNullable<AIInterpretation['result']['answer']> = [];
  if (paragraph) {
    if (evidence.status !== 'exploratory' || !Array.isArray(result.answer) || result.answer.length < 3 || result.answer.length > 5) return null;
    for (const clause of result.answer) {
      if (!object(clause) || !text(clause.text, 200) || !text(clause.evidence_id, 3) ||
          !evidence.facts.some(fact => fact.id === clause.evidence_id) || /[\r\n]/.test(clause.text)) return null;
      answer.push({evidence_id: clause.evidence_id, text: clause.text});
    }
    const same = (a: typeof overview, b: typeof overview) => a.evidence_id === b.evidence_id && a.text === b.text;
    if (!same(answer[0], overview) || !same(answer[answer.length - 1], uncertainties[0]) ||
        findings.some(finding => !answer.slice(1, -1).some(clause => same(clause, {...finding, text: finding.interpretation})))) return null;
  }
  return {package_id: evidence.package_id, model: value.model,
    prompt_version: paragraph ? 'research_interpretation_v2' : 'research_interpretation_v1',
    verification: paragraph ? 'evidence_bound_clause_allowlist' : 'scope_ids_framing_and_numeric_text_checks',
    result: {language, scope: evidence.scope, status: evidence.status,
      overview, findings, uncertainties, questions, ...(paragraph ? {answer} : {})}};
}
