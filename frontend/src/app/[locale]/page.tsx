import {hasLocale} from 'next-intl';
import {setRequestLocale} from 'next-intl/server';
import {notFound} from 'next/navigation';
import {headers} from 'next/headers';
import {Link, redirect} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {CaseStudyGallery} from '@/components/case-gallery';

const homeCopy = {
  tr: {
    eyebrow: 'YEREL DİKKAT & KAMUSAL SÖYLEM GÖZLEMEVİ',
    headline: 'Dikkat zirvelerinden doğrulanmış kanıta.',
    intro: 'Google Trends ilgisi, çok dilli Wikipedia okumaları, kaynak doğrulamalı AI Olay Dedektifi ve 4 boyutlu Hissiyat söylem analizini tek bir sessiz, yüksek hassasiyetli stüdyoda inceleyin.',
    primaryCta: '360° Konu Analizi Başlat',
    geoCta: 'Küresel Yayılım Haritası',
    casesCta: 'Vaka Galerisi',
    resultsCta: 'Kayıtlı Sonuçlar',
    enginesHeading: 'Araştırma Motorları',
    enginesSub: 'Herhangi bir konu için gerçek zamanlı ölçüm, küresel yayılım veya yerel metin örüntüsü başlatın.',
    featuredHeading: 'Seçili Vakalar',
    featuredSub: 'Gerçek dikkat örüntülerini, plato ayrımını ve öncül-ardıl gecikmeleri tek tıkla canlı çalıştırın.',
    allCases: 'Tüm 8 Vakayı Gör →',
    engines: [
      {
        href: '/research?preset=unified-360',
        badge: '360° STÜDYO',
        title: '360° Konu Analizi',
        body: 'Canlı Google Trends, Wikipedia + düzenleme patlamaları, AI Olay Dedektifi, Hissiyat söylemi ve Küresel Harita tek çalışmada.',
        dot: '#38BDF8',
      },
      {
        href: '/research?preset=geo-map',
        badge: 'KÜRESEL HARİTA',
        title: 'Küresel Yayılım Haritası',
        body: '14 benchmark ülkede Google Trends arama ilgisini ve 16 Wikipedia dil sürümündeki okuma yayılımını haritada karşılaştırın.',
        dot: '#FB7185',
      },
      {
        href: '/research?preset=discourse',
        badge: '4 BOYUTLU NLP',
        title: 'Canlı İnsan Söylemi (Hissiyat)',
        body: 'Bluesky, Mastodon, Lemmy ve Hacker News paylaşımlarını RAM içi PII temizliğiyle 4 boyutlu Hissiyat ve temalara ayırın.',
        dot: '#34D399',
      },
      {
        href: '/research?preset=text',
        badge: 'YEREL LABORATUVAR',
        title: 'Kendi Metinlerinizde Örüntü Bulun',
        body: 'İzinli yerel CSV metin derlemenizde tekrarlanan ifadeleri ve konu kümelerini tamamen cihaz içi inceleyin.',
        dot: '#FBBF24',
      },
    ],
    trustLine: 'Yalnızca RAM gizlilik sınırı · Ham üçüncü taraf gönderileri asla PostgreSQL veya dışa aktarımlara yazılmaz · Zaman örtüşmesi nedensellik kanıtlamaz.',
  },
  en: {
    eyebrow: 'LOCAL PUBLIC-ATTENTION & DISCOURSE OBSERVATORY',
    headline: 'From attention spikes to verified evidence.',
    intro: 'Inspect live Google Trends interest, multilingual Wikipedia readership, an evidence-gated AI Event Detective, and 4-dimension Hissiyat discourse inside one focused studio.',
    primaryCta: 'Launch 360° Study',
    geoCta: 'Global Spread Map',
    casesCta: 'Case Gallery',
    resultsCta: 'Saved Results',
    enginesHeading: 'Research Engines',
    enginesSub: 'Start a live multi-source study, explore global attention spread, or analyze your own local texts.',
    featuredHeading: 'Featured Cases',
    featuredSub: 'Real attention spikes, plateau vs. news separation, and lead-lag patterns—ready to run live in 1 click.',
    allCases: 'Browse All 8 Cases →',
    engines: [
      {
        href: '/research?preset=unified-360',
        badge: '360° STUDIO',
        title: '360° Topic Study',
        body: 'Live Google Trends, Wikipedia views + edit bursts, AI Event Detective, 4-dim Hissiyat discourse, and Global Map in one run.',
        dot: '#38BDF8',
      },
      {
        href: '/research?preset=geo-map',
        badge: 'GLOBAL MAP',
        title: 'Global Spread Map',
        body: 'Compare consistently scaled Google Trends interest across 14 countries and readership across 16 Wikipedia language editions.',
        dot: '#FB7185',
      },
      {
        href: '/research?preset=discourse',
        badge: '4-DIM NLP',
        title: 'Live Public Discourse (Hissiyat)',
        body: 'Profile PII-scrubbed Bluesky, Mastodon, Lemmy, and Hacker News posts into 4 Hissiyat dimensions and theme clusters.',
        dot: '#34D399',
      },
      {
        href: '/research?preset=text',
        badge: 'LOCAL LAB',
        title: 'Find Patterns in Your Own Texts',
        body: 'Analyze recurring expressions and topic clusters inside your own permitted CSV text collection entirely locally.',
        dot: '#FBBF24',
      },
    ],
    trustLine: 'RAM-only privacy boundary · Raw third-party posts never enter PostgreSQL or exported files · Temporal overlap never proves causation.',
  },
} as const;

export default async function HomePage({params, searchParams}: {
  params: Promise<{locale: string}>; searchParams: Promise<{source?: string | string[]}>;
}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const {source} = await searchParams;
  if (source === 'trends') return redirect({href: '/research?preset=trends-live', locale});
  if (source === 'simulation') return redirect({href: '/research?preset=unified-360', locale});

  const local = isLocalCatalogRequest(await headers());
  const copy = homeCopy[locale];

  return (
    <main id="main-content" tabIndex={-1} className="product-shell studio-home">
      <section className="obs-hero" aria-labelledby="product-title">
        <div className="obs-hero-copy">
          <p className="obs-eyebrow">{copy.eyebrow}</p>
          <h1 id="product-title">{copy.headline}</h1>
          <p className="obs-hero-lede">{copy.intro}</p>
          <div className="obs-hero-actions">
            <Link className="entry-action" href="/research?preset=unified-360">{copy.primaryCta} →</Link>
            <Link className="product-secondary" href="/research?preset=geo-map">{copy.geoCta}</Link>
            <Link className="product-secondary" href="/cases">{copy.casesCta}</Link>
            {local && <Link className="entry-link obs-inline-link" href="/results">{copy.resultsCta}</Link>}
          </div>
        </div>

        <div className="obs-telemetry-card" aria-hidden="true">
          <div className="obs-telemetry-head">
            <span className="obs-telemetry-dot" />
            <span>OBSERVATORY · LIVE TELEMETRY</span>
            <span className="obs-telemetry-tag">4 LAYERS</span>
          </div>
          <svg viewBox="0 0 320 104" className="obs-telemetry-svg">
            <defs>
              <linearGradient id="obs-hero-grad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.26" />
                <stop offset="100%" stopColor="#38BDF8" stopOpacity="0" />
              </linearGradient>
            </defs>
            <line x1="0" y1="26" x2="320" y2="26" stroke="currentColor" strokeOpacity="0.08" />
            <line x1="0" y1="56" x2="320" y2="56" stroke="currentColor" strokeOpacity="0.08" />
            <line x1="0" y1="86" x2="320" y2="86" stroke="currentColor" strokeOpacity="0.08" />
            <path d="M8,82 L38,78 L68,80 L98,71 L128,74 L158,52 L188,16 L218,38 L248,54 L278,61 L312,58 L312,98 L8,98 Z" fill="url(#obs-hero-grad)" />
            <path d="M8,82 L38,78 L68,80 L98,71 L128,74 L158,52 L188,16 L218,38 L248,54 L278,61 L312,58" fill="none" stroke="#38BDF8" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M8,86 L38,85 L68,83 L98,80 L128,78 L158,74 L188,46 L218,22 L248,48 L278,65 L312,67" fill="none" stroke="#34D399" strokeWidth="1.8" strokeDasharray="4 3" strokeLinecap="round" />
            <circle cx="188" cy="16" r="8" fill="#FB7185" fillOpacity="0.22" />
            <circle cx="188" cy="16" r="3.6" fill="#FB7185" />
            <circle cx="218" cy="22" r="3.2" fill="#34D399" />
          </svg>
          <div className="obs-telemetry-foot">
            <span><i style={{background: '#38BDF8'}} />Trends</span>
            <span><i style={{background: '#34D399'}} />Wikipedia (+1d)</span>
            <span><i style={{background: '#FB7185'}} />Verified Spike</span>
          </div>
        </div>
      </section>

      <section className="studio-section" aria-labelledby="engines-heading">
        <div className="studio-section-head">
          <div>
            <h2 id="engines-heading">{copy.enginesHeading}</h2>
            <p>{copy.enginesSub}</p>
          </div>
        </div>
        <div className="studio-engine-grid">
          {copy.engines.map(engine => (
            <Link key={engine.href} href={engine.href} className="obs-engine-card">
              <div className="obs-engine-meta">
                <i className="obs-dot" style={{background: engine.dot}} aria-hidden="true" />
                <span>{engine.badge}</span>
              </div>
              <h3>{engine.title}</h3>
              <p>{engine.body}</p>
              <span className="obs-engine-arrow" aria-hidden="true">→</span>
            </Link>
          ))}
        </div>
      </section>

      <section className="studio-section" aria-labelledby="featured-cases-heading">
        <div className="studio-section-head">
          <div>
            <h2 id="featured-cases-heading">{copy.featuredHeading}</h2>
            <p>{copy.featuredSub}</p>
          </div>
          <Link className="entry-link" href="/cases">{copy.allCases}</Link>
        </div>
        <CaseStudyGallery compact limit={4} />
      </section>

      <p className="studio-trust-bar">{copy.trustLine}</p>
    </main>
  );
}
