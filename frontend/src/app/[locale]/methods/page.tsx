import {headers} from 'next/headers';
import {hasLocale} from 'next-intl';
import {routing} from '@/i18n/routing';
import {notFound} from 'next/navigation';
import {setRequestLocale} from 'next-intl/server';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {Link} from '@/i18n/navigation';

const methodsCopy = {
  tr: {
    eyebrow: 'MİMARİ VE BİLİMSEL GÜVEN',
    title: 'Hissiyat Sistem Mimarisi',
    subtitle: 'Her bulgu canlı kamusal API’lerden paralel olarak toplanır, RAM içi gizlilik filtresinden geçer, deterministik istatistikle süzülür ve doğrulama kapısı olmadan gösterilmez.',
    diagramLabel: 'Hissiyat uçtan uca veri işleme ve doğrulama hattı diyagramı',
    diagramStages: [
      {title: '1. Canlı & Belge Girişi', lines: ['Trends API · Wikimedia', 'Çevrim İçi Söylem · PDF / CSV'], accent: '#38BDF8'},
      {title: '2. Süzgeç & Yerel AI', lines: ['RAM PII · Haber/Bot Süzgeci', 'Yerel RTX Qwen2.5-Instruct'], accent: '#34D399'},
      {title: '3. Sinyal & Kanıt Kapısı', lines: ['MAD / Plato / Gecikme', 'E1..En · Gemini Doğrulama'], accent: '#FB7185'},
      {title: '4. 360° Stüdyo & Çıktı', lines: ['Küresel Harita · Metin Akışı', 'PostgreSQL · MD / JSON / PDF'], accent: '#FBBF24'},
    ],
    pillars: [
      {
        num: '01',
        tag: 'VERİ HATTI',
        dot: '#38BDF8',
        title: '3 Katmanlı Canlı Veri Hattı',
        summary: 'Tek bir konu sorgusu üç bağımsız katmanı paralel çalıştırır; bir kaynak kesilse bile diğerleri çalışmayı sürdürür.',
        bullets: [
          'Katman 1 — Dikkat & Harita: Wikimedia günlük görüntülemeleri, 16 dil sürümü yayılımı, revizyon patlamaları ve canlı Google Trends API v1beta.',
          'Katman 2 — Deterministik Sinyaller: Kayar medyan/MAD anomali tespiti, çok günlük trafik platosu ayrımı ve seriler arası öncül-ardıl gecikme.',
          'Katman 3 — İnsan Söylemi Süzgeci & Yerel RTX Qwen2.5-Instruct: Bluesky, Mastodon, Lemmy ve HN söylemi haber portalları, skor botları ve ilgisiz eşleşmelerden ayıklanır; ardından Sözlük v1 ve yerel RTX 3060 üzerinde 4-bit NF4/FP16 Qwen2.5-Instruct (pragmatik TR/EN duruş + ikinci aşama haber/bot kapısı) ile TF-IDF/NMF temalara ayrıştırılır.',
        ],
      },
      {
        num: '02',
        tag: 'HALÜSİNASYON KALKANI',
        dot: '#FB7185',
        title: 'İddia Doğrulama Kapısı (Claim Gate)',
        summary: 'AI Olay Dedektifi (Gemini) yalnızca tarihli açık kaynak kanıtlarına bağlı olarak sentez yapar ve otomatik kapıdan geçer.',
        bullets: [
          'Zirve penceresi [t−2g, t+2g] içinde MediaWiki revizyon özetleri ve Google News RSS başlıkları E1..En kartlarına toplanır.',
          'Her hipotez geçerli bir kanıt kimliğine [E#] bağlanmak zorundadır; uydurma URL veya dayanaksız sayısal iddia otomatik olarak düşürülür.',
          'Yeterli tarihsel kanıt yoksa model zorunlu çekimserlik (abstention) uygular ve belirsizliği açıkça bildirir.',
        ],
      },
      {
        num: '03',
        tag: 'GİZLİLİK SINIRI',
        dot: '#34D399',
        title: 'Yalnızca RAM Gizlilik Sınırı',
        summary: 'Üçüncü taraf sosyal medya gönderileri hiçbir aşamada kalıcı depolamaya veya dışa aktarım dosyalarına yazılmaz.',
        bullets: [
          'Haber/bot hesap kontrolü yalnızca geçici RAM içinde çalışıp kimlikler anında atılır; ardından Unicode uyumlu PII temizliği (@kullanıcılar, e-postalar, telefonlar, bağlantılar ve URL parçaları) uygulanır.',
          'PostgreSQL geçmişine kaydetme anında ham alıntılar (excerpts) tamamen silinir; yalnızca toplulaştırılmış Hissiyat sayıları ve temalar saklanır.',
          'Markdown (.md), JSON (.json) ve PDF dışa aktarımları sıfır ham gönderi, sıfır @handle ve sıfır API anahtarı garantisi taşır.',
        ],
      },
      {
        num: '04',
        tag: 'BİLİMSEL DİSİPLİN',
        dot: '#FBBF24',
        title: 'Nedensellik ve Temsil Disiplini',
        summary: 'Hissiyat her sonucu ölçüm sınırlarıyla birlikte sunar; korelasyonu asla kanıtlanmış nedensellik gibi göstermez.',
        bullets: [
          'Zaman örtüşmesi nedensellik değildir: Bir arama zirvesiyle aynı güne denk gelen haber olası bir katalizör hipotezidir.',
          'Ölçüm dürüstlüğü: Wikipedia görüntülemeleri tekil kişileri saymaz; Google Trends mutlak hacim değil göreli endekstir.',
          'Temsil uyarısı: Açık platform paylaşımları kolayda örneklemdir, genel nüfus anketi yerine geçmez.',
        ],
      },
    ],
    toolsTitle: 'Stüdyo Araçları & Arşivler',
    textLab: 'Metin & Makale Labı (TXT/MD/CSV/PDF)',
    geoMap: 'Küresel Yayılım Haritası',
    catalog: 'Kaynak Kataloğu',
    cases: 'Vaka Galerisi (12 Vaka)',
    historicalTitle: 'Tarihsel Doğrulama Referansları (Pol.is & Civil Comments)',
    historicalBody: 'Önceki aşamalarda doğrulanan sabit tarihsel veri kümelerine (Pol.is 2019 Biyoçeşitlilik oylaması ve Civil Comments 2015–2017 haber yorumları) doğrudan erişebilirsiniz.',
  },
  en: {
    eyebrow: 'ARCHITECTURE & SCIENTIFIC TRUST',
    title: 'Hissiyat System Architecture',
    subtitle: 'Every finding is collected in parallel from live public APIs, scrubbed in volatile RAM, filtered by deterministic statistics, and verified before display.',
    diagramLabel: 'Hissiyat end-to-end live data pipeline and verification gate diagram',
    diagramStages: [
      {title: '1. Live & Doc Ingest', lines: ['Trends API · Wikimedia', 'Online Discourse · PDF / CSV'], accent: '#38BDF8'},
      {title: '2. Funnel & Local AI', lines: ['RAM PII · Human-Only Gate', 'Local RTX Qwen2.5-Instruct'], accent: '#34D399'},
      {title: '3. Signals & Claim Gate', lines: ['MAD / Plateau / Peak Lag', 'E1..En · Gemini Grounding'], accent: '#FB7185'},
      {title: '4. 360° Studio & Export', lines: ['Global Map · Text Flow', 'PostgreSQL · MD / JSON / PDF'], accent: '#FBBF24'},
    ],
    pillars: [
      {
        num: '01',
        tag: 'DATA PIPELINE',
        dot: '#38BDF8',
        title: '3-Layer Live Data Pipeline',
        summary: 'One topic query launches three independent layers in parallel; partial upstream errors degrade gracefully without aborting the study.',
        bullets: [
          'Layer 1 — Attention & Global Map: Wikimedia daily pageviews, 16-edition multilingual spread, revision bursts, and live Google Trends API v1beta.',
          'Layer 2 — Deterministic Signals: Rolling-median/MAD anomaly spikes, multi-day traffic plateau separation, and cross-source lead/lag timing.',
          'Layer 3 — Human-Only Discourse Funnel & Local RTX Qwen2.5-Instruct: Open social feeds filter out news wires, match bots, and off-topic hits before aggregation; remaining authentic human comments and Text Lab documents (.txt/.md/.csv/.pdf) fuse Lexical v1 with local RTX 3060 4-bit NF4/FP16 Qwen2.5-Instruct (pragmatic TR/EN stance + second-pass news/bot gate) and TF-IDF/NMF themes.',
        ],
      },
      {
        num: '02',
        tag: 'ANTI-HALLUCINATION',
        dot: '#FB7185',
        title: 'Claim Verification Gate',
        summary: 'The AI Event Detective (Gemini) synthesizes strictly from dated open-source evidence and passes a deterministic verification gate.',
        bullets: [
          'Dated MediaWiki revision summaries and Google News RSS headlines within [t−2d, t+2d] are packaged as verified E1..En cards.',
          'Every hypothesis must cite a valid evidence ID [E#]; fabricated URLs or ungrounded numbers are automatically stripped.',
          'When dated evidence does not corroborate a spike, the analyst explicitly abstains and explains coverage limits.',
        ],
      },
      {
        num: '03',
        tag: 'PRIVACY BOUNDARY',
        dot: '#34D399',
        title: 'RAM-Only Privacy Boundary',
        summary: 'Raw third-party social posts remain strictly in transient memory and never enter PostgreSQL or exported files.',
        bullets: [
          'News/bot account filtering runs transiently in RAM and discards identities immediately, followed by Unicode-safe PII scrubbing (@handles, emails, phones, URLs, and truncated slugs).',
          'Saving a run to local PostgreSQL strips all raw excerpts and stores only anonymized aggregate counts, themes, and caveats.',
          '1-click Markdown (.md), JSON (.json), and Print/PDF exports guarantee zero raw posts, zero @handles, and zero secrets.',
        ],
      },
      {
        num: '04',
        tag: 'MEASUREMENT HONESTY',
        dot: '#FBBF24',
        title: 'Non-Causation & Representativeness Discipline',
        summary: 'Every study pairs quantitative signals with explicit measurement boundaries—never presenting correlation as proven causation.',
        bullets: [
          'Temporal overlap is not causation: dated news around a spike is framed strictly as a grounded hypothesis.',
          'Measurement clarity: Wikipedia pageviews do not count unique individuals; Google Trends measures relative search interest, not raw query volume.',
          'Sample boundaries: open-platform discourse is a convenience sample, not a representative population poll.',
        ],
      },
    ],
    toolsTitle: 'Studio Tools & Verification Archives',
    textLab: 'Text & Article Lab (TXT/MD/CSV/PDF)',
    geoMap: 'Global Spread Map',
    catalog: 'Source Catalog',
    cases: 'Case Gallery (12 Cases)',
    historicalTitle: 'Historical Verification References (Pol.is & Civil Comments)',
    historicalBody: 'Access the static historical validation benchmarks (Pol.is 2019 Biodiversity vote and Civil Comments 2015–2017 news comments) directly.',
  },
} as const;

export default async function MethodsPage({params}: {params: Promise<{locale: string}>}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const copy = methodsCopy[locale];
  const local = isLocalCatalogRequest(await headers());

  return (
    <main id="main-content" tabIndex={-1} className="product-shell entry-page methods-page">
      <header className="studio-subhero">
        <p className="obs-eyebrow">{copy.eyebrow}</p>
        <h1>{copy.title}</h1>
        <p>{copy.subtitle}</p>
      </header>

      {/* Custom Vector SVG System Architecture Pipeline Diagram */}
      <figure className="product-result-card methods-diagram-card" data-testid="methods-architecture-svg">
        <svg viewBox="0 0 1080 164" role="img" aria-label={copy.diagramLabel} className="methods-diagram-svg">
          <defs>
            <marker id="obs-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M0,1 L9,5 L0,9 Z" fill="currentColor" opacity="0.55" />
            </marker>
          </defs>
          {copy.diagramStages.map((stage, idx) => {
            const x = 14 + idx * 268;
            return (
              <g key={stage.title}>
                <rect
                  x={x}
                  y={16}
                  width={244}
                  height={132}
                  rx={12}
                  className="diagram-node-box"
                />
                <circle cx={x + 22} cy={46} r={5.5} fill={stage.accent} />
                <text x={x + 36} y={50} className="diagram-node-title">{stage.title}</text>
                <text x={x + 20} y={84} className="diagram-node-sub">
                  {stage.lines.map((line, pIdx) => (
                    <tspan key={line} x={x + 20} dy={pIdx === 0 ? 0 : 22}>{line}</tspan>
                  ))}
                </text>
                {idx < 3 && (
                  <line
                    x1={x + 248}
                    y1={82}
                    x2={x + 264}
                    y2={82}
                    stroke="currentColor"
                    strokeOpacity="0.45"
                    strokeWidth="2"
                    markerEnd="url(#obs-arrow)"
                  />
                )}
              </g>
            );
          })}
        </svg>
      </figure>

      {/* Symmetric 2x2 Architecture & Trust Grid */}
      <div className="methods-pillar-grid">
        {copy.pillars.map(pillar => (
          <article key={pillar.num} className="methods-pillar-card">
            <div className="methods-pillar-head">
              <span className="methods-pillar-num">
                <i className="obs-dot" style={{background: pillar.dot}} aria-hidden="true" />
                {pillar.num}
              </span>
              <span className="methods-pillar-tag">{pillar.tag}</span>
            </div>
            <h2>{pillar.title}</h2>
            <p className="methods-pillar-summary">{pillar.summary}</p>
            <ul className="methods-pillar-list">
              {pillar.bullets.map(item => <li key={item}>{item}</li>)}
            </ul>
          </article>
        ))}
      </div>

      <section className="product-result-card methods-tools-strip" aria-labelledby="methods-tools-heading">
        <h2 id="methods-tools-heading">{copy.toolsTitle}</h2>
        <div className="product-actions">
          <Link className="entry-action" href="/cases">{copy.cases}</Link>
          <Link className="product-secondary" href="/research?preset=geo-map">{copy.geoMap}</Link>
          {local && <Link className="product-secondary" href="/research?preset=text">{copy.textLab}</Link>}
          <Link className="product-secondary" href="/catalog">{copy.catalog}</Link>
        </div>
        <details id="historical-methods" className="product-disclosure">
          <summary>{copy.historicalTitle}</summary>
          <p className="result-chart-note">{copy.historicalBody}</p>
          <div className="product-actions">
            <Link className="entry-link" href="/cases/polis">Pol.is · Biodiversity (2019)</Link>
            <Link className="entry-link" href="/cases/comments">Civil Comments · Wages & Jobs (2015–2017)</Link>
          </div>
        </details>
      </section>
    </main>
  );
}
