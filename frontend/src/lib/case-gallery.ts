export type CaseCategoryId =
  | 'climate_policy'
  | 'tech_ai'
  | 'gaming_culture'
  | 'cinema_media'
  | 'economy_markets'
  | 'city_weather'
  | 'sports';

export type CaseStudyMode = 'unified_360' | 'compare';

export type CasePrefill = {
  topic: string;
  wiki_article: string;
  topics?: string[];
  wiki_articles?: (string | undefined)[];
  topic_b?: string;
  wiki_article_b?: string;
  language: 'tr' | 'en';
  geo: string;
  window: '30d' | '60d' | '90d';
};

export type BilingualText = {
  tr: string;
  en: string;
};

export type CaseStudyItem = {
  id: string;
  mode: CaseStudyMode;
  category: CaseCategoryId;
  accent: string;
  title: BilingualText;
  hook: BilingualText;
  angleBadge: BilingualText;
  whyItMatters: BilingualText;
  patternToWatch: BilingualText;
  suggestedComparison: BilingualText;
  tags: {tr: string[]; en: string[]};
  sparkline: number[];
  highlightIndex: number;
  prefill: CasePrefill;
  prefillByLocale?: {tr?: CasePrefill; en?: CasePrefill};
};

export const CASE_CATEGORIES: {
  id: CaseCategoryId;
  accent: string;
  label: BilingualText;
}[] = [
  {id: 'climate_policy', accent: '#10B981', label: {tr: 'İklim & Politika', en: 'Climate & Policy'}},
  {id: 'tech_ai', accent: '#6366F1', label: {tr: 'Teknoloji & Yapay Zeka', en: 'Tech & AI'}},
  {id: 'gaming_culture', accent: '#38BDF8', label: {tr: 'Oyun & Kültür', en: 'Gaming & Culture'}},
  {id: 'cinema_media', accent: '#EC4899', label: {tr: 'Sinema & Medya', en: 'Cinema & Media'}},
  {id: 'economy_markets', accent: '#F59E0B', label: {tr: 'Ekonomi & Piyasalar', en: 'Economy & Markets'}},
  {id: 'city_weather', accent: '#0EA5E9', label: {tr: 'Kent & Hava', en: 'City & Weather'}},
  {id: 'sports', accent: '#FB7185', label: {tr: 'Spor', en: 'Sports'}},
];

// First 4 items power the Home showcase (4 distinct domains, ZERO F1 dominance:
// Climate & Policy, Gaming & Culture, Tech & AI, Economy & Markets).
export const CASE_GALLERY: CaseStudyItem[] = [
  // 1. Home #1 — Climate & Policy (360°, TR/TR)
  {
    id: 'cop31-antalya',
    mode: 'unified_360',
    category: 'climate_policy',
    accent: '#10B981',
    title: {
      tr: 'COP31 (Antalya İklim Zirvesi)',
      en: 'COP31 (Antalya Climate Summit)',
    },
    hook: {
      tr: 'Antalya’daki küresel iklim zirvesinin Türkiye aramaları, çok dilli Wikipedia okumaları ve canlı kamuoyu tepkilerine yansımasını inceleyin.',
      en: 'Track how the Antalya climate summit translates into live Turkish search spikes, Wikipedia edits, and public policy discourse.',
    },
    angleBadge: {
      tr: '360° Küresel → Yerel',
      en: '360° Global → Local',
    },
    whyItMatters: {
      tr: 'Uluslararası iklim zirveleri diplomasi manşetleriyle ani dikkat zirveleri üretir; AI Olay Dedektifi bu kırılmaları tarihli açık kaynaklarla doğrular.',
      en: 'Global climate summits trigger sharp diplomatic attention bursts that the AI Event Detective grounds in dated open sources.',
    },
    patternToWatch: {
      tr: 'Zirve günlerindeki eş zamanlı Google Trends + Wikipedia zirveleri, küresel yayılım haritası ve Endişe & Eleştiri / Bilgi Arayışı dengesi.',
      en: 'Convergent Google Trends + Wikipedia spikes on summit dates, global spread across editions, and Concern vs. Question balance.',
    },
    suggestedComparison: {
      tr: 'COP31 vs. El Niño canlı karşılaştırmasıyla iklim politikası ve küresel hava olayı söylemini yan yana kıyaslayın.',
      en: 'Launch COP31 vs. El Niño in Compare Live to contrast climate policy debate against weather-event discourse.',
    },
    tags: {
      tr: ['cop31', 'antalya', 'iklim', 'zirve', 'politika', 'türkiye'],
      en: ['cop31', 'antalya', 'climate', 'summit', 'policy', 'turkey'],
    },
    sparkline: [14, 18, 22, 27, 45, 76, 95, 88, 61, 44, 33, 25, 21, 19],
    highlightIndex: 6,
    prefill: {
      topic: 'COP31',
      wiki_article: 'COP31',
      language: 'tr',
      geo: 'TR',
      window: '30d',
    },
  },
  // 2. Home #2 — Gaming & Culture (360°, EN/Global)
  {
    id: 'gta-vi-launch',
    mode: 'unified_360',
    category: 'gaming_culture',
    accent: '#38BDF8',
    title: {
      tr: 'GTA VI',
      en: 'GTA VI',
    },
    hook: {
      tr: 'Küresel oyun kültürünün en büyük gündemindeki fragman/çıkış dalgalarını, Wikipedia düzenleme patlamalarını ve oyuncu hissiyatını görün.',
      en: 'Inspect global hype waves, Wikipedia edit bursts, and real player excitement vs. delay frustration around GTA VI.',
    },
    angleBadge: {
      tr: '360° Küresel Kültür',
      en: '360° Global Culture',
    },
    whyItMatters: {
      tr: 'Büyük eğlence ve oyun lansmanları birkaç saat içinde onlarca dilde eş zamanlı arama ve açık platform tartışması yaratır.',
      en: 'Blockbuster game announcements trigger synchronized multilingual readership spikes and vibrant fan discourse within hours.',
    },
    patternToWatch: {
      tr: 'Duyuru günlerindeki keskin dikey sıçrama, Olumlu & Destek ile fiyat/erteleme odaklı Endişe & Eleştiri dengesi.',
      en: 'Sharp vertical spikes on announcement days alongside Positive & Support excitement vs. pricing/delay critique.',
    },
    suggestedComparison: {
      tr: 'Nintendo Switch 2 vs. PlayStation 5 karşılaştırmasıyla yazılım heyecanını donanım rekabetiyle kıyaslayın.',
      en: 'Pair with Nintendo Switch 2 vs. PlayStation 5 to contrast software hype against console hardware rivalry.',
    },
    tags: {
      tr: ['gta vi', 'oyun', 'rockstar', 'kültür', 'küresel'],
      en: ['gta vi', 'gaming', 'rockstar', 'culture', 'global'],
    },
    sparkline: [32, 35, 39, 44, 41, 89, 98, 76, 63, 54, 49, 52, 47, 45],
    highlightIndex: 6,
    prefill: {
      topic: 'GTA VI',
      wiki_article: 'Grand Theft Auto VI',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  },
  // 3. Home #3 — Tech & AI (3-Way Compare Live, EN/Global)
  {
    id: 'chatgpt-gemini-claude',
    mode: 'compare',
    category: 'tech_ai',
    accent: '#6366F1',
    title: {
      tr: 'ChatGPT vs. Gemini vs. Claude',
      en: 'ChatGPT vs. Gemini vs. Claude',
    },
    hook: {
      tr: 'Üç öncü yapay zekâ asistanının küresel ilgi ölçeğini, geliştirici deneyimi paylaşımlarını ve ortak/özgün tartışma temalarını tek ekranda canlı kıyaslayın.',
      en: 'Compare three frontier AI assistants live—multi-line attention curves, developer experience vs. critique face-offs, and shared vs. unique themes.',
    },
    angleBadge: {
      tr: '3’lü Canlı Karşılaştırma',
      en: '3-Way Live Compare',
    },
    whyItMatters: {
      tr: 'Yeni model sürümleri ve fiyat/limit değişiklikleri, üç büyük ekosistem arasındaki kullanıcı tercihlerini ve eleştiri odaklarını hızla ayrıştırır.',
      en: 'Rapid model launches and pricing changes separate everyday workflow praise from reliability or limit critique across all three ecosystems.',
    },
    patternToWatch: {
      tr: '3 çizgili Trends/Wiki grafiği, Deneyim & Gözlem lideri ve Ortak Temalar ile her modele özgü tartışma sütunları.',
      en: '3-line Trends/Wiki trajectories, Experience & Observation leader, and Shared vs. model-unique theme columns.',
    },
    suggestedComparison: {
      tr: 'AB Yapay Zekâ Yasası 360° vakasıyla birlikte inceleyerek ürün rekabetini düzenleyici gündemle birleştirin.',
      en: 'Review alongside the EU AI Act 360° case to link consumer model rivalry with regulatory debate.',
    },
    tags: {
      tr: ['chatgpt', 'gemini', 'claude', 'yapay zeka', 'karşılaştırma'],
      en: ['chatgpt', 'gemini', 'claude', 'ai', 'comparison'],
    },
    sparkline: [52, 56, 59, 64, 71, 86, 78, 72, 68, 75, 92, 83, 77, 74],
    highlightIndex: 10,
    prefill: {
      topic: 'ChatGPT',
      wiki_article: 'ChatGPT',
      topics: ['ChatGPT', 'Gemini', 'Claude'],
      wiki_articles: ['ChatGPT', 'Google Gemini', 'Claude (AI)'],
      topic_b: 'Gemini',
      wiki_article_b: 'Google Gemini',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  },
  // 4. Home #4 — Economy & Markets (Compare Live A vs. B — localized TR: Bitcoin vs. Altın / EN: Bitcoin vs. Gold)
  {
    id: 'bitcoin-vs-gold',
    mode: 'compare',
    category: 'economy_markets',
    accent: '#F59E0B',
    title: {
      tr: 'Bitcoin vs. Altın',
      en: 'Bitcoin vs. Gold',
    },
    hook: {
      tr: 'Dijital varlık ve geleneksel güvenli limanın arama dalgalarını, makro kaygı söylemini ve yatırımcı hissiyatını yan yana ölçün.',
      en: 'Contrast digital vs. traditional safe-haven attention curves, macro-risk concern deltas, and investor themes side by side.',
    },
    angleBadge: {
      tr: 'Canlı A vs. B',
      en: 'Live A vs. B',
    },
    whyItMatters: {
      tr: 'Piyasa oynaklığı dönemlerinde Bitcoin ve altın aramaları farklı günlerde zirve yapabilir; kamuoyu söylemi risk algısındaki ayrışmayı gösterir.',
      en: 'During macro volatility, crypto and gold often peak on different catalysts while public discourse reveals diverging risk perceptions.',
    },
    patternToWatch: {
      tr: 'Zirve zamanlaması farkı, Endişe & Eleştiri ile İhtiyaç & Soru oranları ve ortak makroekonomi temaları.',
      en: 'Peak-timing divergence, Concern & Critique vs. Need & Question deltas, and overlapping macroeconomic themes.',
    },
    suggestedComparison: {
      tr: 'Türkiye Enflasyon 360° çalışmasıyla varlık ilgisini yerel ekonomik gündemle ilişkilendirin.',
      en: 'Pair with the Turkish Inflation 360° study to connect global asset interest with local cost-of-living discourse.',
    },
    tags: {
      tr: ['bitcoin', 'altın', 'ekonomi', 'piyasalar', 'karşılaştırma'],
      en: ['bitcoin', 'gold', 'economy', 'markets', 'crypto', 'comparison'],
    },
    sparkline: [44, 49, 53, 68, 74, 62, 58, 83, 94, 79, 69, 64, 71, 67],
    highlightIndex: 8,
    prefill: {
      topic: 'Bitcoin',
      wiki_article: 'Bitcoin',
      topics: ['Bitcoin', 'Gold'],
      wiki_articles: ['Bitcoin', 'Gold'],
      topic_b: 'Gold',
      wiki_article_b: 'Gold',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
    prefillByLocale: {
      tr: {
        topic: 'Bitcoin',
        wiki_article: 'Bitcoin',
        topics: ['Bitcoin', 'Altın'],
        wiki_articles: ['Bitcoin', 'Altın'],
        topic_b: 'Altın',
        wiki_article_b: 'Altın',
        language: 'tr',
        geo: 'TR',
        window: '30d',
      },
    },
  },
  // 5. Climate & Policy — Compare Live A vs. B (EN/Global)
  {
    id: 'cop31-vs-el-nino',
    mode: 'compare',
    category: 'climate_policy',
    accent: '#10B981',
    title: {
      tr: 'COP31 vs. El Niño',
      en: 'COP31 vs. El Niño',
    },
    hook: {
      tr: 'İklim diplomasisi zirvesi ile küresel meteoroloji döngüsü arasındaki dikkat ritmi ve kamusal kaygı farkını canlı karşılaştırın.',
      en: 'Contrast climate-policy summit attention against global El Niño weather-cycle curiosity and public concern.',
    },
    angleBadge: {
      tr: 'Canlı A vs. B',
      en: 'Live A vs. B',
    },
    whyItMatters: {
      tr: 'Politika odaklı iklim gündemleri kurumsal eleştiri üretirken, doğa olayları daha çok bilgi arayışı ve yerel deneyim anlatıları doğurur.',
      en: 'Policy summits tend to drive governance critique, whereas meteorological phenomena elicit information-seeking and lived weather observations.',
    },
    patternToWatch: {
      tr: 'İhtiyaç & Bilgi Arayışı ile Endişe & Eleştiri arasındaki puan farkı ve ortak iklim/sıcaklık kavramları.',
      en: 'Delta between Need & Question and Concern & Critique alongside shared climate and temperature themes.',
    },
    suggestedComparison: {
      tr: 'COP31 Türkiye 360° çalışmasını açarak yerel Türkçe gündemi küresel İngilizce tartışmayla kıyaslayın.',
      en: 'Open the Turkish COP31 360° case to compare local Turkish debate against global English coverage.',
    },
    tags: {
      tr: ['cop31', 'el nino', 'iklim', 'hava', 'politika', 'karşılaştırma'],
      en: ['cop31', 'el nino', 'climate', 'weather', 'policy', 'comparison'],
    },
    sparkline: [21, 25, 31, 46, 72, 91, 84, 62, 48, 43, 39, 36, 31, 28],
    highlightIndex: 5,
    prefill: {
      topic: 'COP31',
      wiki_article: '2026 United Nations Climate Change Conference',
      topic_b: 'El Niño',
      wiki_article_b: 'El Niño',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  },
  // 6. Tech & AI — 360° (EN/Global)
  {
    id: 'eu-ai-act',
    mode: 'unified_360',
    category: 'tech_ai',
    accent: '#6366F1',
    title: {
      tr: 'AB Yapay Zekâ Yasası (EU AI Act)',
      en: 'EU AI Act',
    },
    hook: {
      tr: 'Avrupa yapay zekâ regülasyonu etrafındaki uygulama dönüm noktalarını, çok dilli ilgiyi ve hukuk/teknoloji söylemini inceleyin.',
      en: 'Inspect compliance milestones, multilingual readership, and legal vs. developer discourse around the EU AI Act.',
    },
    angleBadge: {
      tr: '360° Regülasyon',
      en: '360° Regulation',
    },
    whyItMatters: {
      tr: 'Teknoloji düzenlemeleri yalnızca politika uzmanlarını değil geliştiricileri, şirketleri ve son kullanıcıları da doğrudan etkiler.',
      en: 'Landmark AI legislation engages regulators, software engineers, and everyday users with sharply distinct questions and concerns.',
    },
    patternToWatch: {
      tr: 'Yürürlük/uyum tarihlerindeki Wikipedia okuma artışları, Küresel Harita’da AB ülke yoğunluğu ve İhtiyaç & Soru payı.',
      en: 'Wikipedia spikes around enforcement deadlines, EU country concentration on the Global Map, and Need & Question share.',
    },
    suggestedComparison: {
      tr: 'ChatGPT vs. Gemini vs. Claude 3’lü karşılaştırmasıyla regülasyon gündemini doğrudan model rekabetiyle kıyaslayın.',
      en: 'Compare alongside ChatGPT vs. Gemini vs. Claude to contrast regulatory scrutiny with product adoption.',
    },
    tags: {
      tr: ['eu ai act', 'yapay zeka', 'regülasyon', 'avrupa', 'hukuk'],
      en: ['eu ai act', 'ai', 'regulation', 'europe', 'policy'],
    },
    sparkline: [19, 23, 28, 34, 62, 84, 71, 52, 41, 38, 44, 49, 36, 32],
    highlightIndex: 5,
    prefill: {
      topic: 'EU AI Act',
      wiki_article: 'Artificial Intelligence Act',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  },
  // 7. Gaming & Culture — Compare Live A vs. B (EN/Global)
  {
    id: 'switch2-vs-ps5',
    mode: 'compare',
    category: 'gaming_culture',
    accent: '#38BDF8',
    title: {
      tr: 'Nintendo Switch 2 vs. PlayStation 5',
      en: 'Nintendo Switch 2 vs. PlayStation 5',
    },
    hook: {
      tr: 'Yeni nesil hibrit konsol ile yerleşik liderin arama ivmesini, oyuncu deneyimlerini ve fiyat/kütüphane tartışmalarını canlı karşılaştırın.',
      en: 'Pit Nintendo Switch 2 against PlayStation 5—compare attention momentum, hands-on player experiences, and pricing/library themes.',
    },
    angleBadge: {
      tr: 'Canlı A vs. B',
      en: 'Live A vs. B',
    },
    whyItMatters: {
      tr: 'Yeni donanım döngüleri yüksek merak ve soru üretirken, yerleşik platformlarda uzun vadeli kullanıcı deneyimi ve oyun kataloğu öne çıkar.',
      en: 'New hardware cycles generate intense specification questions while mature consoles center on lived gameplay and ecosystem value.',
    },
    patternToWatch: {
      tr: 'Çift çizgili Trends eğrisi, Deneyim & Gözlem farkı ve ortak (oyunlar, fiyat, özel yapımlar) ile özgün konsol temaları.',
      en: 'Dual-line Trends trajectory, Experience & Observation gap, and Shared vs. console-specific themes.',
    },
    suggestedComparison: {
      tr: 'GTA VI 360° vakasıyla birlikte inceleyerek yıl sonu oyun piyasasının tamamını görün.',
      en: 'Explore alongside GTA VI 360° to map the broader year-end gaming landscape.',
    },
    tags: {
      tr: ['nintendo switch 2', 'playstation 5', 'konsol', 'oyun', 'karşılaştırma'],
      en: ['nintendo switch 2', 'playstation 5', 'console', 'gaming', 'comparison'],
    },
    sparkline: [38, 42, 47, 55, 69, 88, 79, 64, 58, 61, 74, 82, 71, 66],
    highlightIndex: 5,
    prefill: {
      topic: 'Nintendo Switch 2',
      wiki_article: 'Nintendo Switch 2',
      topic_b: 'PlayStation 5',
      wiki_article_b: 'PlayStation 5',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  },
  // 8. Cinema & Media — 360° (EN/Global)
  {
    id: 'spotify-wrapped',
    mode: 'unified_360',
    category: 'cinema_media',
    accent: '#EC4899',
    title: {
      tr: 'Spotify Wrapped',
      en: 'Spotify Wrapped',
    },
    hook: {
      tr: 'Aralık ayının en belirgin mevsimsel dijital kültür patlamasını, kullanıcı paylaşımlarını ve tasarım/AI özet tepkilerini canlı yakalayın.',
      en: 'Capture December’s signature seasonal cultural spike alongside firsthand user reactions and feature critiques.',
    },
    angleBadge: {
      tr: '360° Mevsimsel Zirve',
      en: '360° Seasonal Spike',
    },
    whyItMatters: {
      tr: 'Spotify Wrapped her Aralık’ta neredeyse sıfırdan dikey bir küresel zirve oluşturur; kişisel deneyim ve ürün eleştirisi için benzersiz bir test vakasıdır.',
      en: 'Every December Spotify Wrapped creates a near-vertical global spike—an ideal showcase for firsthand Experience vs. Critique NLP.',
    },
    patternToWatch: {
      tr: 'Dikey anomali zirvesi, yüksek Deneyim & Gözlem payı ve Bluesky/Mastodon’da gerçek kullanıcı yorumları.',
      en: 'Near-vertical anomaly spike, elevated Experience & Observation share, and rich first-person social posts.',
    },
    suggestedComparison: {
      tr: 'Avengers: Doomsday vs. Dune: Part Three ile müzik/platform kültürünü sinema gündemiyle kıyaslayın.',
      en: 'Compare with Avengers: Doomsday vs. Dune: Part Three to contrast seasonal music culture with cinema anticipation.',
    },
    tags: {
      tr: ['spotify wrapped', 'müzik', 'medya', 'aralık', 'kültür'],
      en: ['spotify wrapped', 'music', 'media', 'december', 'culture'],
    },
    sparkline: [6, 7, 8, 9, 12, 18, 98, 91, 64, 39, 25, 19, 15, 12],
    highlightIndex: 6,
    prefill: {
      topic: 'Spotify Wrapped',
      wiki_article: 'Spotify Wrapped',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  },
  // 9. Cinema & Media — Compare Live A vs. B (EN/Global)
  {
    id: 'avengers-vs-dune',
    mode: 'compare',
    category: 'cinema_media',
    accent: '#EC4899',
    title: {
      tr: 'Avengers: Doomsday vs. Dune: Part Three',
      en: 'Avengers: Doomsday vs. Dune: Part Three',
    },
    hook: {
      tr: 'Aralık 2026 gişe rekabetinin iki dev yapımını dikkat eğrileri, hayran beklentisi ve eleştirel söylem açısından yan yana karşılaştırın.',
      en: 'Compare December 2026’s marquee box-office showdown across attention curves, fan anticipation, and critical themes.',
    },
    angleBadge: {
      tr: 'Canlı A vs. B',
      en: 'Live A vs. B',
    },
    whyItMatters: {
      tr: 'Aynı dönemdeki iki dev sinema olayı farklı izleyici kitlelerini ve çok farklı destek/şüphe dinamiklerini harekete geçirir.',
      en: 'Two competing tentpole releases mobilize distinct fandoms and sharply different excitement vs. skepticism profiles.',
    },
    patternToWatch: {
      tr: 'Wikipedia okuma vs. Google Trends karşılaştırması, Olumlu & Destek farkı ve ortak gişe/fragman temaları.',
      en: 'Wikipedia vs. Google Trends trajectories, Positive & Support deltas, and shared trailer/cast themes.',
    },
    suggestedComparison: {
      tr: 'Spotify Wrapped 360° vakasıyla Aralık ayı eğlence gündemini bütüncül olarak inceleyin.',
      en: 'Pair with Spotify Wrapped 360° for a complete December entertainment pulse.',
    },
    tags: {
      tr: ['avengers', 'dune', 'sinema', 'film', 'gişe', 'karşılaştırma'],
      en: ['avengers', 'dune', 'cinema', 'movies', 'box office', 'comparison'],
    },
    sparkline: [28, 34, 39, 45, 58, 74, 86, 79, 82, 95, 89, 77, 72, 68],
    highlightIndex: 9,
    prefill: {
      topic: 'Avengers: Doomsday',
      wiki_article: 'Avengers: Doomsday',
      topic_b: 'Dune: Part Three',
      wiki_article_b: 'Dune: Part Three',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  },
  // 10. Economy & Markets — 360° (TR/TR)
  {
    id: 'enflasyon-tr',
    mode: 'unified_360',
    category: 'economy_markets',
    accent: '#F59E0B',
    title: {
      tr: 'Enflasyon (Türkiye Gündemi)',
      en: 'Inflation (Turkey Economic Pulse)',
    },
    hook: {
      tr: 'Aylık TÜİK veri günlerindeki arama zirvelerini, AI Olay Dedektifi haber doğrulamasını ve gündelik yaşam maliyeti söylemini izleyin.',
      en: 'Track monthly inflation-release spikes in Turkey, AI Event Detective news grounding, and everyday cost-of-living discourse.',
    },
    angleBadge: {
      tr: '360° Makro Gündem',
      en: '360° Macro Pulse',
    },
    whyItMatters: {
      tr: 'Resmî makroekonomi açıklamaları düzenli takvim zirveleri oluşturur; Hissiyat boyutları fiyat kaygısı ve beklenti sorularını ayrıştırır.',
      en: 'Scheduled macroeconomic releases create crisp calendar spikes while Hissiyat separates cost anxiety from policy questions.',
    },
    patternToWatch: {
      tr: 'Veri açıklanma günlerindeki keskin Trends sıçramaları, Endişe & Eleştiri payı ve Türkçe tema kümeleri.',
      en: 'Sharp Trends jumps on release days, Concern & Critique share, and Turkish economic theme clusters.',
    },
    suggestedComparison: {
      tr: 'Bitcoin vs. Altın canlı karşılaştırmasıyla yerel enflasyon ilgisini alternatif varlık arayışıyla kıyaslayın.',
      en: 'Contrast with Bitcoin vs. Gold to connect domestic inflation focus with global store-of-value interest.',
    },
    tags: {
      tr: ['enflasyon', 'ekonomi', 'türkiye', 'tüik', 'fiyat', 'piyasa'],
      en: ['inflation', 'economy', 'turkey', 'prices', 'macro'],
    },
    sparkline: [31, 33, 88, 62, 41, 35, 34, 37, 39, 44, 42, 38, 36, 40],
    highlightIndex: 2,
    prefill: {
      topic: 'Enflasyon',
      wiki_article: 'Enflasyon',
      language: 'tr',
      geo: 'TR',
      window: '30d',
    },
  },
  // 11. City & Weather — 360° Methodological Plateau Case (TR/TR)
  {
    id: 'istanbul-yagis-plato',
    mode: 'unified_360',
    category: 'city_weather',
    accent: '#0EA5E9',
    title: {
      tr: 'İstanbul Yağış & Soğuk Hava (Plato vs. Olay)',
      en: 'Istanbul Rain & Cold Snap (Plateau vs. Event)',
    },
    hook: {
      tr: 'Tek günlük keskin hava olayı zirvesini çok günlük haber dışı trafik platosundan nasıl ayırdığımızı canlı metodoloji vakasında görün.',
      en: 'See our signature methodological case separating a sharp weather spike from a multi-day non-news traffic plateau.',
    },
    angleBadge: {
      tr: 'Plato vs. Olay',
      en: 'Plateau vs. Event',
    },
    whyItMatters: {
      tr: 'Ham trafikteki her yükseliş gerçek bir haber değildir; düzenleme hareketliliği düşük düz platolar çoğu zaman yönlendirme veya önbellek etkisidir.',
      en: 'Not every jump in raw views is breaking news: multi-day flat plateaus with low article edits often signal platform referrals.',
    },
    patternToWatch: {
      tr: 'Anomali dedektöründeki “Plato” rozeti, eş zamanlı Vikipedi düzenlemeleri ve yerel söylemdeki hava/ulaşım deneyimleri.',
      en: '“Plateau” badges in the anomaly strip, concurrent Wikipedia edits, and localized weather/commute experiences.',
    },
    suggestedComparison: {
      tr: 'COP31 (Antalya) 360° çalışmasıyla yerel kent hava gündemini ulusal iklim gündemiyle kıyaslayın.',
      en: 'Compare with COP31 (Antalya) 360° to contrast localized weather events with national climate discourse.',
    },
    tags: {
      tr: ['istanbul', 'yağış', 'soğuk hava', 'plato', 'şehir', 'metodoloji'],
      en: ['istanbul', 'rain', 'weather', 'plateau', 'city', 'methodology'],
    },
    sparkline: [22, 24, 23, 62, 63, 61, 62, 26, 25, 29, 94, 45, 28, 25],
    highlightIndex: 10,
    prefill: {
      topic: 'İstanbul',
      wiki_article: 'İstanbul',
      language: 'tr',
      geo: 'TR',
      window: '30d',
    },
  },
  // 12. Sports — Compare Live A vs. B (EN/Global — 1 balanced sports card, NOT on Home)
  {
    id: 'hamilton-vs-verstappen',
    mode: 'compare',
    category: 'sports',
    accent: '#FB7185',
    title: {
      tr: 'Lewis Hamilton vs. Max Verstappen',
      en: 'Lewis Hamilton vs. Max Verstappen',
    },
    hook: {
      tr: 'Formula 1’in iki küresel ikonu arasındaki yarış haftası zirvelerini, taraftar desteği ve eleştiri ayrışmasını canlı karşılaştırın.',
      en: 'Compare two Formula 1 icons live—race-weekend attention peaks, supporter vs. critic deltas, and distinctive fan themes.',
    },
    angleBadge: {
      tr: 'Canlı A vs. B',
      en: 'Live A vs. B',
    },
    whyItMatters: {
      tr: 'Aynı spor ekosistemindeki iki figür, yarış hafta sonlarında eş zamanlı zirve yaparken bambaşka hayran/eleştiri profilleri sergileyebilir.',
      en: 'Two rivals in the same sport often peak on identical race dates while generating sharply different praise vs. critique ratios.',
    },
    patternToWatch: {
      tr: 'Yarış hafta sonlarındaki çakışan zirveler, Olumlu & Destek / Endişe & Eleştiri farkı ve özgün takım temaları.',
      en: 'Convergent race-weekend spikes, Positive vs. Concern deltas, and team-specific theme clusters.',
    },
    suggestedComparison: {
      tr: 'Sonuç ekranındaki “360° Detayını Aç” bağlantılarıyla iki sürücünün AI Olay Dedektifi kanıtlarını ayrı ayrı inceleyin.',
      en: 'Use the “Open Full 360°” links inside the result to inspect each driver’s AI Event Detective evidence.',
    },
    tags: {
      tr: ['lewis hamilton', 'max verstappen', 'formula 1', 'spor', 'karşılaştırma'],
      en: ['lewis hamilton', 'max verstappen', 'formula 1', 'sports', 'comparison'],
    },
    sparkline: [46, 51, 48, 54, 63, 59, 88, 94, 79, 64, 58, 72, 85, 69],
    highlightIndex: 7,
    prefill: {
      topic: 'Lewis Hamilton',
      wiki_article: 'Lewis Hamilton',
      topic_b: 'Max Verstappen',
      wiki_article_b: 'Max Verstappen',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  },
];

export function normalizeTurkishSearch(text: string): string {
  return text
    .replace(/İ/g, 'i')
    .replace(/I/g, 'ı')
    .toLowerCase()
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .replace(/ı/g, 'i')
    .replace(/\s+/g, ' ')
    .trim();
}

export function casePrefillForLocale(item: CaseStudyItem, locale: 'tr' | 'en' = 'en'): CasePrefill {
  return item.prefillByLocale?.[locale] ?? item.prefill;
}

export function filterCaseGallery(
  items: readonly CaseStudyItem[],
  options: {query?: string; category?: CaseCategoryId | 'all'; locale?: 'tr' | 'en'},
): CaseStudyItem[] {
  const cat = options.category ?? 'all';
  const q = normalizeTurkishSearch(options.query ?? '');
  return items.filter(item => {
    if (cat !== 'all' && item.category !== cat) return false;
    if (!q) return true;
    const haystack = normalizeTurkishSearch([
      item.title.tr,
      item.title.en,
      item.hook.tr,
      item.hook.en,
      item.angleBadge.tr,
      item.angleBadge.en,
      item.prefill.topic,
      item.prefill.wiki_article,
      ...(item.prefill.topics ?? []),
      ...(item.prefillByLocale?.tr?.topics ?? []),
      item.prefill.topic_b ?? '',
      item.prefill.wiki_article_b ?? '',
      ...item.tags.tr,
      ...item.tags.en,
    ].join(' '));
    return haystack.includes(q);
  });
}

export function caseLive360Href(item: CaseStudyItem, locale: 'tr' | 'en' = 'en'): string {
  const pref = casePrefillForLocale(item, locale);
  if (item.mode === 'compare') {
    const topicList = pref.topics && pref.topics.length >= 2
      ? pref.topics.slice(0, 4)
      : [pref.topic, pref.topic_b ?? ''].filter(Boolean);
    if (topicList.length > 2) {
      const params = new URLSearchParams({
        preset: 'compare',
        topics: topicList.join(','),
        lang: pref.language,
        geo: pref.geo,
        days: pref.window,
      });
      if (pref.wiki_articles?.some(Boolean)) {
        params.set('wikis', topicList.map((_, i) => pref.wiki_articles?.[i] ?? '').join('|'));
      }
      return `/research?${params.toString()}`;
    }
    if (topicList.length === 2) {
      const params = new URLSearchParams({
        preset: 'compare',
        topicA: topicList[0],
        topicB: topicList[1],
        lang: pref.language,
        geo: pref.geo,
        days: pref.window,
      });
      const wA = pref.wiki_articles?.[0] ?? pref.wiki_article;
      const wB = pref.wiki_articles?.[1] ?? pref.wiki_article_b;
      if (wA) params.set('wikiA', wA);
      if (wB) params.set('wikiB', wB);
      return `/research?${params.toString()}`;
    }
  }
  const params = new URLSearchParams({
    preset: 'unified-360',
    topic: pref.topic,
    wiki: pref.wiki_article,
    lang: pref.language,
    geo: pref.geo,
    window: pref.window,
  });
  return `/research?${params.toString()}`;
}

export const QUICK_PICK_TOPICS: Record<'tr' | 'en', readonly string[]> = {
  tr: ['COP31', 'GTA VI', 'Spotify Wrapped', 'İstanbul yağış', 'Bitcoin', 'Altın'],
  en: ['GTA VI', 'Spotify Wrapped', 'COP31', 'EU AI Act', 'Avengers: Doomsday', 'Bitcoin'],
};

export const caseGalleryCopy = {
  tr: {
    eyebrow: 'Küratörlü Çok-Alanlı Araştırma Arşivi',
    title: 'Vaka Galerisi (12 Vaka)',
    subtitle: 'İklim, yapay zekâ, oyun, sinema, ekonomi ve kent gündeminden 6 tekil 360° çalışma ile 6 canlı çoklu karşılaştırmayı tek tıkla başlatın.',
    searchPlaceholder: 'Vaka, konu veya etiket ara… (örn. COP31, GTA VI, ChatGPT, Bitcoin, Altın, İstanbul)',
    allCategories: 'Tümü',
    runLive: '360° Canlı Analiz Et',
    runCompare: 'Canlı Karşılaştır',
    previewOpen: 'Vaka Rehberi',
    previewClose: 'Rehberi Gizle',
    whyItMatters: 'Neden önemli?',
    patternToWatch: 'Hangi örüntüye bakmalı?',
    suggestedComparison: 'Önerilen devam adımı',
    noMatches: 'Aramanızla eşleşen vaka bulunamadı. Filtreleri temizleyip tekrar deneyin.',
    clearFilters: 'Filtreleri temizle',
    resultCount: '{count} vaka gösteriliyor',
    archiveTitle: 'Tarihsel Doğrulama Arşivleri (Pol.is & Civil Comments)',
    archiveIntro: 'Sabit tarihsel doğrulama vakalarını incelemek isterseniz doğrudan açabilirsiniz.',
  },
  en: {
    eyebrow: 'Curated Multi-Domain Research Archive',
    title: 'Case Study Gallery (12 Cases)',
    subtitle: 'Launch 6 single-topic 360° studies and 6 live multi-topic comparisons across climate, AI, gaming, cinema, markets, and urban life in 1 click.',
    searchPlaceholder: 'Search cases, topics, or tags… (e.g. COP31, GTA VI, ChatGPT, Bitcoin, Istanbul)',
    allCategories: 'All',
    runLive: 'Run Live 360°',
    runCompare: 'Compare Live',
    previewOpen: 'Case Guide',
    previewClose: 'Hide Guide',
    whyItMatters: 'Why it matters',
    patternToWatch: 'What pattern to look for',
    suggestedComparison: 'Suggested next step',
    noMatches: 'No curated cases match your search. Try clearing the filters.',
    clearFilters: 'Clear filters',
    resultCount: 'Showing {count} cases',
    archiveTitle: 'Historical Verification Archives (Pol.is & Civil Comments)',
    archiveIntro: 'Open the static historical validation archives directly if needed.',
  },
} as const;
