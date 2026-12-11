'use client';

import {useState, useSyncExternalStore} from 'react';
import {useLocale} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {CrossStudyForm} from './cross-study';
import {ExploreStudyForm} from './explore-study-form';
import {LiveCompareForm} from './live-compare';
import {LiveDiscourseForm, type DiscoursePrefill} from './live-discourse';
import {LiveTrendsForm, WikiTrendsForm} from './trends-live';
import {Unified360Form, type Unified360Prefill} from './unified-360';
import {WikiPageviewsForm} from './wiki-pageviews';
import {StandaloneGlobalMapForm} from './world-map';
import type {LiveComparePrefill} from '@/lib/live-compare';
import {
  isResearchMethod,
  primaryResearchMethods,
  readJourneyInput,
  secondaryResearchMethods,
  type JourneyInput,
  type ResearchMethod,
} from '@/lib/research-journey-scope';

const copy = {
  tr: {
    eyebrow: 'CANLI ARAŞTIRMA STÜDYOSU',
    title: 'Bir araştırma başlatın',
    intro: 'Canlı bir analiz motoru seçin; isterseniz kendi CSV verinizi içe aktarın.',
    question: 'Araştırma sorusu (isteğe bağlı)',
    example: 'Örn. Yapay zekâya ilgi son 30 günde nasıl değişti?',
    method: 'Canlı araştırma motorları',
    secondaryLabel: 'Veri İçe Aktar (CSV) & Ek Araçlar',
    textLabLink: 'Metin Örüntü Labı',
    methods: {
      'unified-360': '★ 360° Konu Analizi',
      compare: '⚖ Canlı Karşılaştır (2–4 Konu)',
      'trends-live': 'Canlı Google Trends',
      pageviews: 'Wikipedia',
      'wiki-trends': 'Wiki + Trends',
      discourse: 'Canlı Söylem (Hissiyat)',
      'geo-map': 'Küresel Yayılım Haritası',
      'wiki-compare': 'İki Wikipedia',
      explore: 'Veri İçe Aktar (CSV)',
      cross: 'Wiki + CSV',
    },
    notes: {
      'unified-360': 'Google Trends, Wikipedia + düzenleme patlamaları, AI Olay Dedektifi ve 4 boyutlu Hissiyat tek ekranda.',
      compare: '2, 3 veya 4 konuyu aynı tarih penceresinde paralel 360° motorla çalıştırıp çok çizgili grafik, Hissiyat farkı ve ortak/özgün temalarla karşılaştırın.',
      'trends-live': 'Resmî Google Trends Research API üzerinden canlı arama ilgisi grafiği.',
      pageviews: 'Tek bir Wikipedia makalesinin günlük görüntülemeleri ve düzenleme patlamaları.',
      'wiki-trends': 'Wikipedia okumaları ile canlı Google Trends ilgisini aynı takvimde eşleştirin.',
      discourse: 'Bluesky, Mastodon, Lemmy ve Hacker News söylemini 4 boyutlu Hissiyat ve temalarla analiz edin.',
      'geo-map': 'Herhangi bir konunun dünya genelinde 14 ülke (Google Trends) ve 16 dil sürümündeki (Wikipedia) yayılımını haritada görün.',
      'wiki-compare': 'İki Wikipedia makalesinin günlük görüntüleme ve düzenleme ritmini kıyaslayın.',
      explore: 'Kendi Google Trends Explore CSV dışa aktarımınızla saatlik veya özel dönem inceleyin.',
      cross: 'Bir Wikipedia makalesini kendi Explore CSV dosyanızla eşleştirin.',
    },
  },
  en: {
    eyebrow: 'LIVE RESEARCH STUDIO',
    title: 'Start a study',
    intro: 'Pick a live discovery engine, or import your own CSV export below.',
    question: 'Research question (optional)',
    example: 'E.g. How did interest in AI shift over the last 30 days?',
    method: 'Live research engines',
    secondaryLabel: 'Import CSV & More Tools',
    textLabLink: 'Text Pattern Lab',
    methods: {
      'unified-360': '★ 360° Topic Study',
      compare: '⚖ Compare Live (2–4 Topics)',
      'trends-live': 'Live Google Trends',
      pageviews: 'Wikipedia',
      'wiki-trends': 'Wiki + Trends',
      discourse: 'Live Discourse (Hissiyat)',
      'geo-map': 'Global Spread Map',
      'wiki-compare': '2 Wikipedia Articles',
      explore: 'Import CSV',
      cross: 'Wiki + CSV',
    },
    notes: {
      'unified-360': 'Live Google Trends, Wikipedia views + edit bursts, AI Event Detective, and 4-dimension Hissiyat in one view.',
      compare: 'Run 2, 3, or 4 topics side-by-side with multi-line attention curves, 4-dimension Hissiyat face-offs, and shared vs. unique themes.',
      'trends-live': 'Live search-interest graph for one or two terms via the official Google Trends Research API.',
      pageviews: 'Daily pageviews and revision bursts for one Wikipedia article.',
      'wiki-trends': 'Align Wikipedia pageviews with live Google Trends interest on a shared calendar.',
      discourse: 'Profile Bluesky, Mastodon, Lemmy, and Hacker News discourse with 4-dimension Hissiyat and themes.',
      'geo-map': 'Explore worldwide interest across 14 benchmark countries (Google Trends) and 16 multilingual Wikipedia editions.',
      'wiki-compare': 'Compare daily views and edit activity for two Wikipedia articles side by side.',
      explore: 'Import your own Google Trends Explore CSV for intraday or custom date ranges.',
      cross: 'Align a Wikipedia article with your own Explore CSV export.',
    },
  },
};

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

export function ResearchJourney({
  preset,
  discoursePrefill,
  unified360Prefill,
  comparePrefill,
}: {
  preset?: ResearchMethod;
  discoursePrefill?: DiscoursePrefill;
  unified360Prefill?: Unified360Prefill;
  comparePrefill?: LiveComparePrefill;
}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const text = copy[language];
  const initialMethod: ResearchMethod = preset ?? 'unified-360';
  const [method, setMethod] = useState<ResearchMethod>(initialMethod);
  const [visited, setVisited] = useState<ResearchMethod[]>([initialMethod]);
  const input = readJourneyInput(useSyncExternalStore(subscribe, snapshot, () => null));
  const journey = {
    ...input,
    setDates: (start: string, end: string) => patchInput({start, end}),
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
    if (value !== 'discourse' && value !== 'unified-360' && value !== 'compare') {
      url.searchParams.delete('topic');
      url.searchParams.delete('topicA');
      url.searchParams.delete('topicB');
      url.searchParams.delete('wikiA');
      url.searchParams.delete('wikiB');
      url.searchParams.delete('lang');
      url.searchParams.delete('wiki');
      url.searchParams.delete('geo');
      url.searchParams.delete('window');
      url.searchParams.delete('days');
    }
    url.hash = '';
    window.history.replaceState(null, '', url.pathname + url.search);
  }

  return (
    <section aria-labelledby="research-journey">
      <header className="studio-subhero">
        <p className="studio-eyebrow">{text.eyebrow}</p>
        <h1 id="research-journey">{text.title}</h1>
        <p>{text.intro}</p>
      </header>

      <div className="study-form studio-method-picker" aria-label={text.method}>
        <fieldset>
          <div className="studio-method-bar" role="group" aria-label={text.method}>
            {primaryResearchMethods.map(value => (
              <button
                type="button"
                key={value}
                className={method === value
                  ? 'entry-action studio-method-btn is-active'
                  : value === 'unified-360'
                    ? 'product-secondary studio-method-btn is-flagship'
                    : 'product-secondary studio-method-btn'}
                data-method={value}
                aria-pressed={method === value}
                onClick={() => select(value)}
              >
                {text.methods[value]}
              </button>
            ))}
          </div>

          <div className="studio-secondary-tools" role="group" aria-label={text.secondaryLabel}>
            <span className="studio-secondary-label">{text.secondaryLabel}:</span>
            {secondaryResearchMethods.map(value => (
              <button
                type="button"
                key={value}
                className={method === value ? 'history-pill is-active' : 'history-pill'}
                data-method={value}
                aria-pressed={method === value}
                onClick={() => select(value)}
              >
                {text.methods[value]}
              </button>
            ))}
            <Link className="history-pill studio-tool-link" href="/research?preset=text">
              {text.textLabLink} ↗
            </Link>
          </div>

          {isResearchMethod(method) && <p className="studio-method-note">{text.notes[method]}</p>}

          <details className="studio-question-disclosure">
            <summary>{text.question}{input.question.trim() ? `: ${input.question.trim()}` : ''}</summary>
            <input
              id="research-question"
              aria-label={text.question}
              placeholder={text.example}
              maxLength={240}
              value={input.question}
              onChange={event => patchInput({question: event.target.value})}
            />
          </details>
        </fieldset>
      </div>

      {visited.includes('unified-360') && (
        <div hidden={method !== 'unified-360'}>
          <Unified360Form journey={journey} active={method === 'unified-360'} prefill={unified360Prefill} />
        </div>
      )}
      {visited.includes('compare') && (
        <div hidden={method !== 'compare'}>
          <LiveCompareForm journey={journey} active={method === 'compare'} prefill={comparePrefill} />
        </div>
      )}
      {hasWiki && (
        <div hidden={!wikiActive}>
          <WikiPageviewsForm journey={journey} comparison={method === 'wiki-compare'} active={wikiActive} />
        </div>
      )}
      {visited.includes('trends-live') && (
        <div hidden={method !== 'trends-live'}>
          <LiveTrendsForm journey={journey} active={method === 'trends-live'} />
        </div>
      )}
      {visited.includes('wiki-trends') && (
        <div hidden={method !== 'wiki-trends'}>
          <WikiTrendsForm journey={journey} active={method === 'wiki-trends'} />
        </div>
      )}
      {visited.includes('discourse') && (
        <div hidden={method !== 'discourse'}>
          <LiveDiscourseForm journey={journey} active={method === 'discourse'} prefill={discoursePrefill} />
        </div>
      )}
      {visited.includes('geo-map') && (
        <div hidden={method !== 'geo-map'}>
          <StandaloneGlobalMapForm active={method === 'geo-map'} initialTopic={input.term || input.article || ''} />
        </div>
      )}
      {visited.includes('explore') && (
        <div hidden={method !== 'explore'}>
          <ExploreStudyForm journey={journey} active={method === 'explore'} />
        </div>
      )}
      {visited.includes('cross') && (
        <div hidden={method !== 'cross'}>
          <CrossStudyForm journey={journey} active={method === 'cross'} />
        </div>
      )}
    </section>
  );
}
