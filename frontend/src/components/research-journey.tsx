'use client';

import {useState, useSyncExternalStore} from 'react';
import {useLocale} from 'next-intl';
import {CrossStudyForm} from './cross-study';
import {ExploreStudyForm} from './explore-study-form';
import {LiveTrendsForm, WikiTrendsForm} from './trends-live';
import {WikiPageviewsForm} from './wiki-pageviews';
import {isResearchMethod, readJourneyInput, researchMethods, type JourneyInput, type ResearchMethod} from '@/lib/research-journey-scope';

const copy = {
  tr: {
    title: 'Bir araştırma başlatın',
    intro: 'Araştırmak istediğiniz konuyu ve kullanacağınız kaynağı seçin.',
    question: 'Araştırma sorusu (isteğe bağlı)', example: 'Örn. Yapay zekâya ilgi ekim ayında nasıl değişti?',
    questionHelp: 'Boş bırakırsanız sonuç, seçtiğiniz maddeleri veya arama terimini kullanır.',
    method: 'Araştırma yöntemi',
    methods: {
      pageviews: 'Bir Wikipedia makalesi',
      'wiki-compare': 'İki Wikipedia makalesi',
      'trends-live': 'Google Trends API (Canlı)',
      'wiki-trends': 'Wikipedia + Google Trends API',
      explore: 'Google Trends CSV',
      cross: 'Wikipedia + Google Trends CSV',
    },
    notes: {
      pageviews: 'Bir makalenin günlük görüntülemeleri.',
      'wiki-compare': 'Aynı günlerde iki makalenin görüntülemeleri.',
      'trends-live': 'Resmî Google Trends Research API üzerinden bir veya iki arama teriminin canlı grafiği.',
      'wiki-trends': 'CSV indirmeden bir Wikipedia makalesi ile canlı Google Trends API arama ilgisini birlikte inceleyin.',
      explore: 'Bir Keşfet CSV dosyası gerekli.',
      cross: 'Bir makale ve aynı konuyu araştırmak için uygun bir Keşfet CSV dosyası gerekli.',
    },
  },
  en: {
    title: 'Start a study',
    intro: 'Choose what to study and the source you want to use.',
    question: 'Research question (optional)', example: 'E.g. How did interest in artificial intelligence change in October?',
    questionHelp: 'If left blank, the result uses the selected articles or search term.',
    method: 'Research method',
    methods: {
      pageviews: 'One Wikipedia article',
      'wiki-compare': 'Two Wikipedia articles',
      'trends-live': 'Google Trends API (Live)',
      'wiki-trends': 'Wikipedia + Live Trends API',
      explore: 'Google Trends CSV',
      cross: 'Wikipedia + Explore CSV',
    },
    notes: {
      pageviews: 'Daily views for one article.',
      'wiki-compare': 'Views for two articles on the same dates.',
      'trends-live': 'Live search-interest graph for one or two terms via Google Trends Research API.',
      'wiki-trends': 'Compare a Wikipedia article directly against live Google Trends API search interest—no CSV export needed.',
      explore: 'Requires a matching Explore CSV file.',
      cross: 'Requires an article and an Explore CSV file suitable for studying the same topic.',
    },
  },
};

// Keep text and date preferences in this tab. File bytes, provider matches,
// permissions and errors belong to their active form and never enter storage.
const storageKey = 'hissiyat.research-input';
let fallback: string | null = null;

function subscribe(update: () => void) {
  window.addEventListener(storageKey, update);
  return () => window.removeEventListener(storageKey, update);
}

function snapshot() {
  try { return window.sessionStorage.getItem(storageKey) ?? fallback; }
  catch { return fallback; }
}

function patchInput(update: Partial<JourneyInput>) {
  fallback = JSON.stringify({...readJourneyInput(snapshot()), ...update});
  try {window.sessionStorage.setItem(storageKey, fallback);}
  catch { /* The current tab still has an in-memory draft. */ }
  window.dispatchEvent(new Event(storageKey));
}

export function ResearchJourney({preset}: {preset?: ResearchMethod}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const text = copy[language];
  const [method, setMethod] = useState<ResearchMethod | undefined>(preset);
  const [visited, setVisited] = useState<ResearchMethod[]>(preset ? [preset] : []);
  const input = readJourneyInput(useSyncExternalStore(subscribe, snapshot, () => null));
  const journey = {
    ...input, setDates: (start: string, end: string) => patchInput({start, end}),
    setArticle: (article: string, edition: 'en' | 'tr') => patchInput({article, edition}),
    setSecondArticle: (secondArticle: string) => patchInput({secondArticle}),
    setTrends: (update: {term?: string; secondTerm?: string; geography?: string}) => patchInput(update),
    finishQuestion: () => {
      if (input.question.trim() && readJourneyInput(snapshot()).question === input.question) patchInput({question: ''});
    },
  };
  const wikiActive = method === 'pageviews' || method === 'wiki-compare';
  const hasWiki = visited.includes('pageviews') || visited.includes('wiki-compare');

  function select(value: ResearchMethod) {
    if (value === method) return;
    setVisited(current => current.includes(value) ? current : [...current, value]);
    setMethod(value);
    const url = new URL(window.location.href);
    url.searchParams.set('preset', value);
    url.searchParams.delete('question');
    url.hash = '';
    window.history.replaceState(null, '', url.pathname + url.search);
  }

  return <section aria-labelledby="research-journey">
    <header className="entry-title"><h1 id="research-journey">{text.title}</h1><p>{text.intro}</p></header>
    <div className="study-form" aria-label={text.method}>
      <fieldset>
        <div className="product-actions" role="group" aria-label={text.method}>
          {researchMethods.map(value => <button type="button" key={value}
            className={method === value ? 'entry-action' : 'product-secondary'}
            data-method={value} aria-pressed={method === value} onClick={() => select(value)}>{text.methods[value]}</button>)}
        </div>
        {isResearchMethod(method) && <p>{text.notes[method]}</p>}
        <label htmlFor="research-question">{text.question}</label>
        <input id="research-question" placeholder={text.example} maxLength={240} value={input.question}
          aria-describedby="research-question-help" onChange={event => patchInput({question: event.target.value})} />
        <p id="research-question-help">{text.questionHelp}</p>
      </fieldset>
    </div>
    {hasWiki && <div hidden={!wikiActive}>
      <WikiPageviewsForm journey={journey} comparison={method === 'wiki-compare'} active={wikiActive} />
    </div>}
    {visited.includes('trends-live') && <div hidden={method !== 'trends-live'}>
      <LiveTrendsForm journey={journey} active={method === 'trends-live'} />
    </div>}
    {visited.includes('wiki-trends') && <div hidden={method !== 'wiki-trends'}>
      <WikiTrendsForm journey={journey} active={method === 'wiki-trends'} />
    </div>}
    {visited.includes('explore') && <div hidden={method !== 'explore'}>
      <ExploreStudyForm journey={journey} active={method === 'explore'} />
    </div>}
    {visited.includes('cross') && <div hidden={method !== 'cross'}>
      <CrossStudyForm journey={journey} active={method === 'cross'} />
    </div>}
  </section>;
}
