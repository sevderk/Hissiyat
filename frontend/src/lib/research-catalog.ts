import {modes} from './trends-study.ts';
import {researchMethods} from './research-journey-scope.ts';

export const questions = ['reading', 'opinion', 'interest', 'text'] as const;
export type Question = typeof questions[number];
export type CatalogStatus = 'ready' | 'input_required' | 'approval_required' | 'semantics_unverified' | 'display_unverified' | 'unavailable';

const subjects: Record<Question, string[]> = {
  reading: ['wikipedia', 'pageviews', 'sayfa görüntüleme'],
  opinion: ['pest control', 'biodiversity', 'zararlı kontrolü', 'biyoçeşitlilik', 'pol.is'],
  interest: ['search interest', 'google trends', 'arama ilgisi', 'artificial intelligence', 'yapay zekâ', 'ai'],
  text: ['wages', 'minimum wage', 'job opportunities', 'civil comments', 'ücretler', 'asgari ücret', 'iş fırsatları'],
};

function normalized(value: string) {
  return value.trim().toLocaleLowerCase('tr').normalize('NFKD').replace(/\p{M}/gu, '').replaceAll('ı', 'i').replace(/\s+/gu, ' ');
}

export function matchCatalogTopic(topic: string) {
  const key = normalized(topic);
  return questions.filter(question => subjects[question].some(subject => normalized(subject) === key));
}

export const catalog = {
  pageviews: {question: 'reading', kind: 'official', revision: 'wikimedia-aqs-per-article-v1', next: '/research?preset=pageviews', tier: 'live'},
  polis: {question: 'opinion', kind: 'historical', revision: 'hivemind-2019-92', next: '/cases/polis', tier: 'available'},
  civil: {question: 'text', kind: 'historical', revision: 'policy-comparison-v2', next: '/cases/comments', tier: 'available'},
  text: {question: 'text', kind: 'user_file', revision: 'local-text-study-v1', next: '/research?preset=text', tier: 'file'},
  explore: {question: 'interest', kind: 'user_file', revision: 'explore-interest-over-time', next: '/research?preset=explore', tier: 'file'},
  trends: {question: 'interest', kind: 'official', revision: 'v1beta', next: null, tier: 'pending'},
  simulation: {question: 'text', kind: 'simulated', revision: 'community-services-fixture', next: '/lab?preset=community', tier: 'simulation'},
  lemmy: {question: 'text', kind: 'candidate', revision: 'lemmy-world-v3-search-pilot', next: null, tier: 'candidate'},
  bluesky: {question: 'text', kind: 'candidate', revision: 'public-appview-pilot', next: null, tier: 'candidate'},
  wikimedia: {question: 'text', kind: 'candidate', revision: 'talk-page-pilot', next: null, tier: 'candidate'},
} as const;

export type SourceId = keyof typeof catalog;
export function isSourceId(value: string): value is SourceId {
  return Object.hasOwn(catalog, value);
}

export type TrendsLocalStatus = {credential_configured: boolean; scope_armed: boolean} | 'unknown' | 'read_only';

export function makeCatalog(local: boolean, state: TrendsLocalStatus) {
  const trends = {
    account: 'verified' as const,
    credential: typeof state === 'object' ? (state.credential_configured ? 'configured' as const : 'missing' as const) : state,
    authorization: typeof state === 'object' ? (state.scope_armed ? 'armed' as const : 'missing' as const) : state,
    semantics: 'unverified' as const,
    display: 'unverified' as const,
    execution: local ? 'b2_pending' as const : 'read_only' as const,
    preferredWhenEligible: true,
  };
  const sources = (Object.keys(catalog) as SourceId[]).map(id => {
    const {tier, ...record} = catalog[id];
    const status: CatalogStatus = tier === 'available' ? 'ready'
      : tier === 'pending' ? 'semantics_unverified'
      : tier === 'candidate' ? 'approval_required'
      : !local ? 'unavailable' : tier === 'file' ? 'input_required' : 'ready';
    return {...record, id, tier, status, next: status === 'ready' || status === 'input_required' ? record.next : null};
  });
  return {mode: local ? 'local' as const : 'read_only' as const, sources, trends};
}

export type ResearchCatalog = ReturnType<typeof makeCatalog>;

const permittedContext = {
  research: {preset: [...researchMethods, 'trends', 'text'], question: questions},
  catalog: {view: ['cases']},
  lab: {preset: ['community']},
} as const;

export function navigationContext(path: string, search: Pick<URLSearchParams, 'getAll'>, hash: string) {
  const section = path.slice(1);
  const keys = Object.hasOwn(permittedContext, section) ? permittedContext[section as keyof typeof permittedContext] : {};
  const query: Record<string, string> = {};
  for (const [key, allowed] of Object.entries(keys)) {
    const values = search.getAll(key);
    if (values.length === 1 && (allowed as readonly string[]).includes(values[0])) query[key] = values[0];
  }
  if (path === '/research' && query.preset === 'text' && search.getAll('collection').length === 1
      && search.getAll('collection')[0] === 'civil') query.collection = 'civil';
  const studyModes = search.getAll('mode');
  if (path === '/research' && query.question === 'interest' && !query.preset && studyModes.length === 1
      && modes.some(item => item === studyModes[0])) query.mode = studyModes[0];
  if (path === '/research/civil-pilot' && search.getAll('study').length === 1
      && search.getAll('study')[0] === 'topics') query.study = 'topics';
  const safeHash = path === '/methods' && hash === '#historical-methods'
    || (path === '/' || path === '/research' && query.question === 'interest') && hash === '#trends-workbench'
    || path === '/research' && hash === '#compatible-sources' && Boolean(query.question)
    || (path === '/research' || path === '/lab') && hash === '#topic-research'
    || path === '/cases/polis' && hash === '#polis-question'
    || path === '/cases/comments' && hash === '#historic-comments-question';
  return {pathname: path, query, hash: safeHash ? hash : undefined};
}
