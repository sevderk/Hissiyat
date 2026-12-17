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
    eyebrow: 'ÇEVRİM İÇİ GÜNDEM VE SÖYLEM ANALİZİ',
    headline: 'Aratmakla yetinmeyin, ötesine geçin.',
    intro: 'Google arama ilgisini, Vikipedi okumalarını ve açık platformlardaki insan yorumlarını bir araya getirin; ilgi artışlarının nedenlerini ve kamuoyu tepkisini tek ekranda görün.',
    primaryCta: '360° Konu Analizi Başlat',
    geoCta: 'Küresel Yayılım Haritası',
    casesCta: 'Vaka Galerisi',
    resultsCta: 'Kayıtlı Sonuçlar',
    telemetryTitle: 'CANLI VERİ AKIŞI',
    telemetryTag: '4 KATMAN',
    telemetryTrends: 'Arama İlgisi',
    telemetryWiki: 'Vikipedi (+1g)',
    telemetrySpike: 'Doğrulanmış Zirve',
    enginesHeading: 'Araştırma Motorları',
    enginesSub: 'Merak ettiğiniz bir konu için canlı analiz başlatın, küresel yayılımı haritada görün veya kendi belgelerinizi inceleyin.',
    featuredHeading: 'Seçili Vakalar',
    featuredSub: 'İklim, oyun, yapay zekâ ve piyasa gündeminden dört farklı örneği tek tıkla canlı çalıştırın.',
    allCases: 'Tüm 12 Vakayı Gör →',
    pulsePromoBadge: 'GÜNDEM NABZI · AYLIK & YILLIK',
    pulsePromoTitle: 'Bu ay ve 2026 boyunca dünyada ve Türkiye\'de ne konuşuldu?',
    pulsePromoBody: 'Artışların nedenlerini, bağlantılı kavramları ve kamuoyu özetini tek ekranda inceleyin.',
    pulsePromoCta: 'Gündem Nabzını Aç →',
    engines: [
      {
        href: '/research?preset=unified-360',
        badge: '360° ANALİZ',
        title: '360° Konu Analizi',
        body: 'Google Trends, Vikipedi okumaları, düzenleme hareketliliği, olay doğrulama ve kamuoyu tepkisi tek raporda.',
        dot: '#0EA5E9',
      },
      {
        href: '/research?preset=geo-map',
        badge: 'KÜRESEL HARİTA',
        title: 'Küresel Yayılım Haritası',
        body: '14 ülkedeki Google Trends arama ilgisini ve 16 Vikipedi dil sürümündeki okuma dağılımını haritada görün.',
        dot: '#FB7185',
      },
      {
        href: '/research?preset=discourse',
        badge: '4 BOYUTLU SÖYLEM',
        title: 'Çevrim İçi İnsan Söylemi',
        body: 'Bluesky, Mastodon, Lemmy ve Hacker News yorumlarını kimlik temizliğiyle 4 boyutlu söylem profiline ve temalara ayırın.',
        dot: '#10B981',
      },
      {
        href: '/research?preset=text',
        badge: 'YEREL LABORATUVAR',
        title: 'Metin & Belge Labı',
        body: 'Kendi metin, CSV veya PDF dosyanızdaki duygu akışını ve konu kümelerini tamamen cihaz içi analiz edin.',
        dot: '#F59E0B',
      },
    ],
    trustLine: 'Yalnızca RAM gizlilik sınırı · Ham üçüncü taraf gönderileri asla PostgreSQL veya dışa aktarımlara yazılmaz · Zaman örtüşmesi nedensellik kanıtlamaz.',
  },
  en: {
    eyebrow: 'ONLINE ATTENTION & PUBLIC DISCOURSE',
    headline: "Don't just search—go beyond it.",
    intro: 'Bring together Google search interest, Wikipedia readership, and public human commentary to see why topics surge and how people respond.',
    primaryCta: 'Launch 360° Study',
    geoCta: 'Global Spread Map',
    casesCta: 'Case Gallery',
    resultsCta: 'Saved Results',
    telemetryTitle: 'LIVE TELEMETRY',
    telemetryTag: '4 LAYERS',
    telemetryTrends: 'Trends',
    telemetryWiki: 'Wikipedia (+1d)',
    telemetrySpike: 'Verified Spike',
    enginesHeading: 'Research Engines',
    enginesSub: 'Start a live multi-source study, explore global attention spread, or analyze your own documents locally.',
    featuredHeading: 'Featured Cases',
    featuredSub: 'Run live studies across four domains—climate, gaming, AI, and markets—in one click.',
    allCases: 'View All 12 Cases →',
    pulsePromoBadge: 'PULSE · MONTHLY & YEARLY',
    pulsePromoTitle: 'What surged worldwide and by country this month—and across 2026?',
    pulsePromoBody: 'See the month’s and 2026’s top-read topics, sourced explanations for each spike, connected concepts, and public commentary on one screen.',
    pulsePromoCta: 'Open Monthly Pulse →',
    engines: [
      {
        href: '/research?preset=unified-360',
        badge: '360° STUDY',
        title: '360° Topic Study',
        body: 'Google Trends, Wikipedia views and edits, sourced event context, public discourse, and Global Map in one report.',
        dot: '#0EA5E9',
      },
      {
        href: '/research?preset=geo-map',
        badge: 'GLOBAL MAP',
        title: 'Global Spread Map',
        body: 'Compare Google Trends interest across 14 countries alongside readership across 16 Wikipedia language editions.',
        dot: '#FB7185',
      },
      {
        href: '/research?preset=discourse',
        badge: '4-DIM DISCOURSE',
        title: 'Online Human Discourse',
        body: 'Profile PII-scrubbed Bluesky, Mastodon, Lemmy, and Hacker News posts into a 4-dimension discourse profile and themes.',
        dot: '#10B981',
      },
      {
        href: '/research?preset=text',
        badge: 'LOCAL LAB',
        title: 'Text & Document Lab',
        body: 'Analyze tone progression and topic clusters in your own text, CSV, or PDF documents entirely on your machine.',
        dot: '#F59E0B',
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

        <div className="obs-telemetry-card" aria-hidden="true" data-testid="home-telemetry-card">
          <div className="obs-telemetry-head">
            <span className="obs-telemetry-dot" />
            <span>{copy.telemetryTitle}</span>
            <span className="obs-telemetry-tag">{copy.telemetryTag}</span>
          </div>
          <svg viewBox="0 0 320 104" className="obs-telemetry-svg">
            <defs>
              <linearGradient id="obs-hero-grad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#0EA5E9" stopOpacity="0.22" />
                <stop offset="100%" stopColor="#0EA5E9" stopOpacity="0" />
              </linearGradient>
            </defs>
            <line x1="0" y1="26" x2="320" y2="26" stroke="currentColor" strokeOpacity="0.08" />
            <line x1="0" y1="56" x2="320" y2="56" stroke="currentColor" strokeOpacity="0.08" />
            <line x1="0" y1="86" x2="320" y2="86" stroke="currentColor" strokeOpacity="0.08" />
            <path d="M8,82 L38,78 L68,80 L98,71 L128,74 L158,52 L188,16 L218,38 L248,54 L278,61 L312,58 L312,98 L8,98 Z" fill="url(#obs-hero-grad)" />
            <path d="M8,82 L38,78 L68,80 L98,71 L128,74 L158,52 L188,16 L218,38 L248,54 L278,61 L312,58" fill="none" stroke="#0EA5E9" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M8,86 L38,85 L68,83 L98,80 L128,78 L158,74 L188,46 L218,22 L248,48 L278,65 L312,67" fill="none" stroke="#10B981" strokeWidth="1.8" strokeDasharray="4 3" strokeLinecap="round" />
            <circle cx="188" cy="16" r="8" fill="#FB7185" fillOpacity="0.22" />
            <circle cx="188" cy="16" r="3.6" fill="#FB7185" />
            <circle cx="218" cy="22" r="3.2" fill="#10B981" />
          </svg>
          <div className="obs-telemetry-foot">
            <span><i style={{background: '#0EA5E9'}} />{copy.telemetryTrends}</span>
            <span><i style={{background: '#10B981'}} />{copy.telemetryWiki}</span>
            <span><i style={{background: '#FB7185'}} />{copy.telemetrySpike}</span>
          </div>
        </div>
      </section>

      <section className="pulse-home-callout" aria-labelledby="pulse-promo-heading">
        <div className="pulse-home-callout-copy">
          <span className="obs-eyebrow">{copy.pulsePromoBadge}</span>
          <h2 id="pulse-promo-heading">{copy.pulsePromoTitle}</h2>
          <p>{copy.pulsePromoBody}</p>
        </div>
        <Link className="entry-action" href="/pulse">{copy.pulsePromoCta}</Link>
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
