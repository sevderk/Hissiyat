export const primaryResearchMethods = ['unified-360', 'compare', 'trends-live', 'pageviews', 'wiki-trends', 'discourse'] as const;
export const secondaryResearchMethods = ['geo-map', 'wiki-compare', 'explore', 'cross'] as const;
export const researchMethods = [...primaryResearchMethods, ...secondaryResearchMethods] as const;
export type ResearchMethod = typeof researchMethods[number];

export function isResearchMethod(value: unknown): value is ResearchMethod {
  return typeof value === 'string' && researchMethods.some(method => method === value);
}

export type JourneyScope = {
  question: string;
  start: string;
  end: string;
  article: string;
  edition?: 'en' | 'tr';
  secondArticle: string;
  term?: string;
  secondTerm?: string;
  geography?: string;
  setDates(start: string, end: string): void;
  setArticle(article: string, edition: 'en' | 'tr'): void;
  setSecondArticle(title: string): void;
  setTrends(update: {term?: string; secondTerm?: string; geography?: string}): void;
  finishQuestion?(): void;
};

export type JourneyInput = Pick<JourneyScope, 'question' | 'start' | 'end' | 'article' | 'edition' | 'secondArticle' | 'term' | 'secondTerm' | 'geography'>;
export const emptyJourney: JourneyInput = {question: '', start: '', end: '', article: '', secondArticle: ''};

export function readJourneyInput(raw: string | null): JourneyInput {
  try {
    const input: unknown = JSON.parse(raw ?? 'null');
    if (!input || typeof input !== 'object' || !('question' in input) || !('start' in input) || !('end' in input)) return emptyJourney;
    const date = (value: unknown) => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : '';
    const title = (value: unknown) => typeof value === 'string' ? value.slice(0, 200) : '';
    const shortText = (value: unknown) => typeof value === 'string' ? value.slice(0, 120) : '';
    return {question: typeof input.question === 'string' ? input.question.slice(0, 240) : '',
      start: date(input.start), end: date(input.end), article: title('article' in input ? input.article : ''),
      secondArticle: title('secondArticle' in input ? input.secondArticle : ''),
      ...('edition' in input && (input.edition === 'tr' || input.edition === 'en') && {edition: input.edition}),
      ...('term' in input && typeof input.term === 'string' && {term: shortText(input.term)}),
      ...('secondTerm' in input && typeof input.secondTerm === 'string' && {secondTerm: shortText(input.secondTerm)}),
      ...('geography' in input && typeof input.geography === 'string'
        && /^(?:worldwide|[A-Z]{2}(?:-[A-Z0-9]{1,3})?)$/.test(input.geography) && {geography: input.geography}),
    };
  } catch {
    return emptyJourney;
  }
}
