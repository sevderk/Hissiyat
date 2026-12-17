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

function StudioCardIcon({kind}: {kind: 'unified-360' | 'compare' | 'geo-map' | 'text-lab'}) {
  const props = {
    width: 16,
    height: 16,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.75,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true as const,
  };
  if (kind === 'unified-360') {
    return (
      <svg {...props}>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 3v4M12 17v4M3 12h4M17 12h4" />
        <circle cx="12" cy="12" r="2.5" />
      </svg>
    );
  }
  if (kind === 'compare') {
    return (
      <svg {...props}>
        <rect x="3" y="4" width="7" height="16" rx="1.5" />
        <rect x="14" y="4" width="7" height="16" rx="1.5" />
        <path d="M6.5 13V9M17.5 15V8" />
      </svg>
    );
  }
  if (kind === 'geo-map') {
    return (
      <svg {...props}>
        <circle cx="12" cy="12" r="9" />
        <path d="M3.6 9h16.8M3.6 15h16.8M12 3a13 13 0 0 0 0 18M12 3a13 13 0 0 1 0 18" />
      </svg>
    );
  }
  return (
    <svg {...props}>
      <path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z" />
      <path d="M14 3v6h6M8 13h8M8 17h5" />
    </svg>
  );
}

const copy = {
  tr: {
    eyebrow: 'ARAŞTIRMA STÜDYOSU',
    title: 'Yeni bir inceleme başlatın',
    intro: 'Aşağıdaki ana çalışma modlarından birini seçin veya tekil kaynak araçlarını açın.',
    question: 'Araştırma sorusu (isteğe bağlı)',
    example: 'Örn. Yapay zekâya ilgi son 30 günde nasıl değişti?',
    method: 'Ana araştırma modları',
    secondaryLabel: 'Diğer Tekil Kaynak & CSV Araçları',
    textLabTitle: 'Metin & Belge Labı',
    textLabDesc: 'Kendi metin, CSV veya PDF dosyanı analiz et',
    primaryCards: {
      'unified-360': {
        title: '360° Konu Analizi',
        desc: 'Arama ilgisi, Vikipedi ve kamuoyu tek ekranda',
      },
      compare: {
        title: 'Canlı Karşılaştırma',
        desc: '2–4 konuyu yan yana kıyasla',
      },
      'geo-map': {
        title: 'Küresel Yayılım Haritası',
        desc: 'Ülke ve dil bazında ilgi dağılımı',
      },
    },
    methods: {
      'unified-360': '360° Konu Analizi',
      compare: 'Canlı Karşılaştırma',
      'geo-map': 'Küresel Yayılım Haritası',
      'trends-live': 'Canlı Google Trends',
      pageviews: 'Tek Wikipedia',
      'wiki-compare': 'İki Wikipedia',
      'wiki-trends': 'Wiki + Trends',
      discourse: 'Çevrim İçi İnsan Söylemi',
      explore: 'Veri İçe Aktar (CSV)',
      cross: 'Wiki + CSV',
    },
    notes: {
      'unified-360': 'Google Trends, Vikipedi okumaları, olay doğrulama ve 4 boyutlu söylem profili tek raporda.',
      compare: '2–4 konuyu aynı dönem içinde karşılaştırın; dikkat eğrilerini ve söylem farklarını yan yana görün.',
      'geo-map': 'Konunun 14 ülkedeki arama ilgisini ve 16 Vikipedi dil sürümündeki okuma dağılımını inceleyin.',
      'trends-live': 'Resmî Google Trends Research API üzerinden canlı arama ilgisi grafiği oluşturun.',
      pageviews: 'Tek bir Vikipedi maddesinin günlük okumalarını ve düzenleme hareketliliğini görün.',
      'wiki-compare': 'İki Vikipedi maddesinin günlük okuma ve düzenleme ritmini yan yana kıyaslayın.',
      'wiki-trends': 'Vikipedi okumaları ile canlı Google Trends ilgisini aynı takvimde eşleştirin.',
      discourse: 'Bluesky, Mastodon, Lemmy ve Hacker News yorumlarını 4 boyutlu söylem profiliyle inceleyin.',
      explore: 'Kendi Google Trends Explore CSV dosyanızla özel dönemleri analiz edin.',
      cross: 'Bir Vikipedi maddesini kendi Explore CSV verinizle aynı eksende karşılaştırın.',
    },
  },
  en: {
    eyebrow: 'RESEARCH STUDIO',
    title: 'Start a new study',
    intro: 'Choose one of the core study modes below, or open specialized single-source tools.',
    question: 'Research question (optional)',
    example: 'E.g. How did interest in AI shift over the last 30 days?',
    method: 'Core research modes',
    secondaryLabel: 'Single-Source & CSV Tools',
    textLabTitle: 'Text & Document Lab',
    textLabDesc: 'Analyze your own text, CSV, or PDF file',
    primaryCards: {
      'unified-360': {
        title: '360° Topic Study',
        desc: 'Search interest, Wikipedia, and discourse in one view',
      },
      compare: {
        title: 'Live Comparison',
        desc: 'Compare 2–4 topics side by side',
      },
      'geo-map': {
        title: 'Global Spread Map',
        desc: 'Interest spread across countries and languages',
      },
    },
    methods: {
      'unified-360': '360° Topic Study',
      compare: 'Live Comparison',
      'geo-map': 'Global Spread Map',
      'trends-live': 'Live Google Trends',
      pageviews: 'Single Wikipedia',
      'wiki-compare': '2 Wikipedia Articles',
      'wiki-trends': 'Wiki + Trends',
      discourse: 'Online Human Discourse',
      explore: 'Import CSV',
      cross: 'Wiki + CSV',
    },
    notes: {
      'unified-360': 'Google Trends, Wikipedia views, evidence-checked event context, and 4-dimension discourse in one report.',
      compare: 'Compare 2–4 topics on a shared timeline with aligned attention curves and discourse contrasts.',
      'geo-map': 'Inspect search interest across 14 countries and readership across 16 Wikipedia editions.',
      'trends-live': 'Plot live search interest via the official Google Trends Research API.',
      pageviews: 'Track daily pageviews and revision bursts for a single Wikipedia article.',
      'wiki-compare': 'Compare daily readership and edit activity across two Wikipedia articles.',
      'wiki-trends': 'Align Wikipedia readership with live Google Trends interest on one calendar.',
      discourse: 'Analyze public commentary from Bluesky, Mastodon, Lemmy, and Hacker News across 4 discourse dimensions.',
      explore: 'Analyze custom or intraday ranges from your own Google Trends Explore CSV export.',
      cross: 'Align a Wikipedia article with your own Google Trends Explore CSV file.',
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
  const [secondaryOpen, setSecondaryOpen] = useState<boolean>(
    () => (secondaryResearchMethods as readonly string[]).includes(initialMethod),
  );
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
  const isSecondaryActive = (secondaryResearchMethods as readonly string[]).includes(method);

  function select(value: ResearchMethod) {
    if (value === method) return;
    setVisited(current => current.includes(value) ? current : [...current, value]);
    setMethod(value);
    if ((secondaryResearchMethods as readonly string[]).includes(value)) {
      setSecondaryOpen(true);
    }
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
          <div className="studio-mode-grid" role="group" aria-label={text.method} data-testid="studio-mode-grid">
            {primaryResearchMethods.map(value => {
              const card = text.primaryCards[value];
              const isActive = method === value;
              return (
                <button
                  type="button"
                  key={value}
                  className={isActive ? 'studio-mode-card is-active' : 'studio-mode-card'}
                  data-method={value}
                  aria-pressed={isActive}
                  onClick={() => select(value)}
                >
                  <span className="studio-mode-icon">
                    <StudioCardIcon kind={value} />
                  </span>
                  <strong className="studio-mode-title">{card.title}</strong>
                  <span className="studio-mode-desc">{card.desc}</span>
                </button>
              );
            })}

            <Link href="/research?preset=text" className="studio-mode-card is-link" data-method="text">
              <span className="studio-mode-icon">
                <StudioCardIcon kind="text-lab" />
              </span>
              <strong className="studio-mode-title">{text.textLabTitle} ↗</strong>
              <span className="studio-mode-desc">{text.textLabDesc}</span>
            </Link>
          </div>

          <div className="studio-secondary-wrap">
            <button
              type="button"
              className={isSecondaryActive ? 'studio-secondary-toggle is-active' : 'studio-secondary-toggle'}
              aria-expanded={secondaryOpen}
              onClick={() => setSecondaryOpen(open => !open)}
            >
              <span>{text.secondaryLabel}</span>
              {isSecondaryActive && <span className="studio-secondary-badge">{text.methods[method]}</span>}
              <svg
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
                className={secondaryOpen ? 'studio-chevron is-open' : 'studio-chevron'}
              >
                <path d="M6 9l6 6 6-6" />
              </svg>
            </button>

            {secondaryOpen && (
              <div className="studio-secondary-strip" role="group" aria-label={text.secondaryLabel}>
                {secondaryResearchMethods.map(value => (
                  <button
                    type="button"
                    key={value}
                    className={method === value ? 'studio-seg-btn is-active' : 'studio-seg-btn'}
                    data-method={value}
                    aria-pressed={method === value}
                    onClick={() => select(value)}
                  >
                    {text.methods[value]}
                  </button>
                ))}
              </div>
            )}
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
