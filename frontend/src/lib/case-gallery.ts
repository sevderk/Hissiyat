export type CaseCategoryId = 'sport' | 'news_disaster' | 'tech_ai' | 'culture_city' | 'science_econ';

export type CasePrefill = {
  topic: string;
  wiki_article: string;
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
};

export const CASE_CATEGORIES: {
  id: CaseCategoryId;
  accent: string;
  label: BilingualText;
}[] = [
  {id: 'sport', accent: '#2563EB', label: {tr: 'Spor', en: 'Sports'}},
  {id: 'news_disaster', accent: '#F43F5E', label: {tr: 'Gündem & Afet', en: 'News & Disasters'}},
  {id: 'tech_ai', accent: '#4338CA', label: {tr: 'Teknoloji & AI', en: 'Tech & AI'}},
  {id: 'culture_city', accent: '#0D9488', label: {tr: 'Kültür & Şehir', en: 'Culture & Cities'}},
  {id: 'science_econ', accent: '#EA580C', label: {tr: 'Bilim & Ekonomi', en: 'Science & Economy'}},
];

export const CASE_GALLERY: CaseStudyItem[] = [
  {
    id: 'kimi-antonelli-f1',
    category: 'sport',
    accent: '#2563EB',
    title: {
      tr: 'Kimi Antonelli & Formula 1',
      en: 'Kimi Antonelli & Formula 1',
    },
    hook: {
      tr: '2026 yarış hafta sonu zirvesi ile Google aramalarından Wikipedia okumalarına uzanan 1 günlük gecikmeyi inceleyin.',
      en: 'Track the 2026 race-weekend spike and the classic 1-day lead from live Google searches to Wikipedia reading.',
    },
    angleBadge: {
      tr: 'Öncül-Ardıl Gecikme',
      en: 'Lead-Lag Timing',
    },
    whyItMatters: {
      tr: 'Canlı spor olaylarında anlık merak önce arama motorlarında patlar; derinlemesine biyografi ve istatistik okuması ertesi gün Wikipedia’da zirve yapar.',
      en: 'During live sports milestones, breaking curiosity peaks first in search engines while deeper biographical reading follows a day later on Wikipedia.',
    },
    patternToWatch: {
      tr: 'Google Trends zirvesi ile Wikipedia sayfa görüntüleme zirvesi arasındaki 1 günlük kayma ve eş zamanlı Vikipedi düzenleme patlaması.',
      en: 'A 1-day offset between the Google Trends peak and Wikipedia pageviews, accompanied by an immediate Wikipedia edit burst.',
    },
    suggestedComparison: {
      tr: 'Aynı dönemdeki Lewis Hamilton 360° çalışmasıyla karşılaştırarak nesil ve taraftar söylemi farkını görün.',
      en: 'Compare side-by-side in /results against Lewis Hamilton over the same window to contrast attention and fan discourse.',
    },
    tags: {
      tr: ['formula 1', 'motorsporları', 'gecikme', 'şampiyonluk', 'spor'],
      en: ['formula 1', 'motorsport', 'lead-lag', 'championship', 'sports'],
    },
    sparkline: [14, 18, 16, 22, 19, 25, 31, 96, 74, 48, 34, 29, 24, 21],
    highlightIndex: 7,
    prefill: {
      topic: 'Kimi Antonelli',
      wiki_article: 'Kimi Antonelli',
      language: 'tr',
      geo: 'TR',
      window: '30d',
    },
  },
  {
    id: 'istanbul-flood-vs-plateau',
    category: 'news_disaster',
    accent: '#F43F5E',
    title: {
      tr: 'İstanbul Şiddetli Yağış & Sel vs. Trafik Platosu',
      en: 'Istanbul Heavy Rain & Flood vs. Traffic Plateau',
    },
    hook: {
      tr: 'Tek günlük keskin sel/hava olayı zirvesini, çok günlük haber dışı trafik platosundan nasıl ayırdığımızı görün.',
      en: 'See how Hissiyat separates a sharp single-day flood spike from a multi-day non-news referral traffic plateau.',
    },
    angleBadge: {
      tr: 'Plato vs. Olay',
      en: 'Plateau vs. Event',
    },
    whyItMatters: {
      tr: 'Ham görüntüleme grafiklerindeki her yükseliş gerçek bir haber değildir; düzenleme hareketliliği düşük çok günlük düz platolar çoğu zaman platform yönlendirmesi veya önbellek etkisidir.',
      en: 'Not every jump in raw views is breaking news: multi-day flat plateaus with near-zero article edits often signal platform referrals or app prefetching.',
    },
    patternToWatch: {
      tr: 'Anomali dedektöründeki “Plato” rozetleri, eş zamanlı Vikipedi düzenleme sayısı ve canlı söylemdeki Endişe & Eleştiri paylaşımları.',
      en: 'Look for “Plateau” chips in the anomaly detector, low concurrent edit counts, and localized Concern & Critique signals in discourse.',
    },
    suggestedComparison: {
      tr: 'Deprem Erken Uyarı vakasıyla karşılaştırarak afet odaklı bilgi arayışı ve yerel eleştiri dengesini kıyaslayın.',
      en: 'Compare against the Earthquake Early Warning case to contrast acute hazard information-seeking against everyday urban critique.',
    },
    tags: {
      tr: ['istanbul', 'sel', 'yağış', 'plato', 'şehir', 'afet'],
      en: ['istanbul', 'flood', 'rain', 'plateau', 'urban', 'weather'],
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
  {
    id: 'ai-chatgpt-competition',
    category: 'tech_ai',
    accent: '#4338CA',
    title: {
      tr: 'Yapay Zeka & ChatGPT Rekabeti',
      en: 'AI & ChatGPT Model Competition',
    },
    hook: {
      tr: 'Sürekli yüksek seyreden teknoloji ilgisini, kamusal söylemdeki somut ürün deneyimi ve eleştiri temalarıyla buluşturun.',
      en: 'Pair persistently elevated search curiosity with concrete user experiences, questions, and critiques in live public discourse.',
    },
    angleBadge: {
      tr: '360° Söylem',
      en: '360° Discourse',
    },
    whyItMatters: {
      tr: 'Yeni model duyuruları yalnızca arama zirvesi üretmez; kullanıcıların iş akışı deneyimleri, gizlilik soruları ve fiyat/kalite eleştirileri açık platformlarda hızla kümelenir.',
      en: 'Major AI model launches generate more than search spikes—workflow experiences, privacy questions, and pricing critiques rapidly cluster across open platforms.',
    },
    patternToWatch: {
      tr: '4 boyutlu Hissiyat profilinde Deneyim & Gözlem ile İhtiyaç & Bilgi Arayışı payı ve TF-IDF/NMF tema kümeleri.',
      en: 'Watch the balance of Experience & Observation vs. Need & Question in the 4-dimension Hissiyat profile alongside TF-IDF/NMF clusters.',
    },
    suggestedComparison: {
      tr: 'Elektrikli Araçlar & Togg çalışmasıyla karşılaştırarak iki farklı teknoloji dönüşümünde kamuoyu hissiyatını kıyaslayın.',
      en: 'Compare with Electric Vehicles & Togg to contrast adoption questions across software AI vs. consumer hardware.',
    },
    tags: {
      tr: ['yapay zeka', 'chatgpt', 'teknoloji', 'llm', 'söylem'],
      en: ['artificial intelligence', 'chatgpt', 'technology', 'llm', 'discourse'],
    },
    sparkline: [42, 46, 51, 48, 55, 68, 61, 59, 64, 88, 79, 71, 66, 69],
    highlightIndex: 9,
    prefill: {
      topic: 'ChatGPT',
      wiki_article: 'ChatGPT',
      language: 'tr',
      geo: 'TR',
      window: '30d',
    },
  },
  {
    id: 'hamilton-vs-antonelli',
    category: 'sport',
    accent: '#2563EB',
    title: {
      tr: 'Lewis Hamilton vs. Kimi Antonelli',
      en: 'Lewis Hamilton vs. Kimi Antonelli',
    },
    hook: {
      tr: 'Köklü şampiyon ile yükselen çaylak arasındaki küresel ilgi ölçeğini ve taraftar hissiyatı kontrastını keşfedin.',
      en: 'Contrast global attention scale and fan sentiment between an established champion and a breakout rookie.',
    },
    angleBadge: {
      tr: 'Karşılaştırmalı Söylem',
      en: 'Cross-Subject Contrast',
    },
    whyItMatters: {
      tr: 'Aynı spor ekosistemindeki iki figür, çok farklı taban okuma hacmine ve farklı olumlu/eleştirel söylem dağılımlarına sahip olabilir.',
      en: 'Two figures inside the exact same sport often exhibit sharply different baseline readership and distinct support-vs-critique profiles.',
    },
    patternToWatch: {
      tr: 'Lewis Hamilton’ın sürekli yüksek taban ilgisi, İngilizce küresel söylemdeki Olumlu & Destek oranı ve /results yan yana karşılaştırma görünümü.',
      en: 'Hamilton’s high global baseline, English-language Positive & Support vs. Critique shares, and side-by-side /results comparison.',
    },
    suggestedComparison: {
      tr: 'Bu çalışmayı ve Kimi Antonelli vakasını yerel geçmişe kaydedip /results ekranında yan yana karşılaştırın.',
      en: 'Save both this study and Kimi Antonelli to PostgreSQL history, then select both in /results for side-by-side comparison.',
    },
    tags: {
      tr: ['lewis hamilton', 'kimi antonelli', 'formula 1', 'karşılaştırma', 'spor'],
      en: ['lewis hamilton', 'kimi antonelli', 'formula 1', 'comparison', 'sports'],
    },
    sparkline: [48, 52, 50, 56, 61, 58, 72, 91, 82, 65, 59, 55, 53, 57],
    highlightIndex: 7,
    prefill: {
      topic: 'Lewis Hamilton',
      wiki_article: 'Lewis Hamilton',
      language: 'en',
      geo: 'worldwide',
      window: '30d',
    },
  },
  {
    id: 'cop31-climate-cities',
    category: 'news_disaster',
    accent: '#F43F5E',
    title: {
      tr: 'COP31 İklim Zirvesi & Kentler',
      en: 'COP31 Climate Summit & Cities',
    },
    hook: {
      tr: 'Küresel iklim gündemi manşetlerinin yerel bilgi arayışı ve kentsel politika tartışmalarına nasıl yansıdığını inceleyin.',
      en: 'Inspect how global climate-summit headlines translate into local search interest and urban policy discussion.',
    },
    angleBadge: {
      tr: 'Küresel → Yerel Etki',
      en: 'Global-to-Local Echo',
    },
    whyItMatters: {
      tr: 'Uluslararası zirveler diplomasi haberleriyle kısa zirveler yaratır; AI Olay Dedektifi bu zirveleri tarihli haber kaynaklarıyla doğrular.',
      en: 'International summits trigger concentrated diplomatic news spikes that the AI Event Detective grounds in dated reporting.',
    },
    patternToWatch: {
      tr: 'Zirve günlerindeki kaynak doğrulanmış haber kartları, Vikipedi düzenlemeleri ve politika tartışmalarındaki Endişe & Eleştiri sinyali.',
      en: 'Verified news cards around summit dates, Wikipedia edits, and Concern & Critique vs. Need & Question balance.',
    },
    suggestedComparison: {
      tr: 'TR ve Dünya Geneli coğrafyalarında iki ayrı 360° çalıştırarak yerel vs. küresel ilgi farkını ölçün.',
      en: 'Run two 360° studies (TR vs. Worldwide) and compare regional vs. global attention patterns.',
    },
    tags: {
      tr: ['iklim', 'cop31', 'kentler', 'çevre', 'politika', 'gündem'],
      en: ['climate', 'cop31', 'cities', 'environment', 'policy', 'summit'],
    },
    sparkline: [12, 15, 19, 24, 38, 64, 89, 82, 57, 41, 30, 22, 18, 16],
    highlightIndex: 6,
    prefill: {
      topic: 'İklim değişikliği',
      wiki_article: 'İklim değişikliği',
      language: 'tr',
      geo: 'TR',
      window: '60d',
    },
  },
  {
    id: 'ev-togg-discourse',
    category: 'tech_ai',
    accent: '#4338CA',
    title: {
      tr: 'Elektrikli Araçlar & Togg',
      en: 'Electric Vehicles & Togg',
    },
    hook: {
      tr: 'Tüketici soruları, gerçek sürüş/şarj deneyimleri ve fiyat-altyapı eleştirilerini tek bir 360° görünümde analiz edin.',
      en: 'Analyze consumer questions, real-world charging/driving experiences, and pricing or infrastructure critiques in one 360° view.',
    },
    angleBadge: {
      tr: 'Tüketici Hissiyatı',
      en: 'Consumer Hissiyat',
    },
    whyItMatters: {
      tr: 'Otomotiv ve enerji dönüşümü gibi somut konularda 4 boyutlu Hissiyat modeli tek boyutlu duygu puanından çok daha zengin içgörü üretir.',
      en: 'On tangible adoption topics like EVs, the 4-dimension Hissiyat lens reveals actionable questions and lived experiences that a single sentiment score hides.',
    },
    patternToWatch: {
      tr: 'İhtiyaç & Bilgi Arayışı (menzil, şarj, fiyat soruları), Deneyim & Gözlem ve güncel model/kampanya haberlerinin arama zirveleri.',
      en: 'Need & Question clusters (range, charging, pricing), Experience narratives, and search spikes tied to announcements.',
    },
    suggestedComparison: {
      tr: 'Yapay Zeka & ChatGPT vakasıyla karşılaştırarak tüketici donanımı vs. yazılım ilgisini inceleyin.',
      en: 'Compare against AI & ChatGPT to contrast consumer mobility adoption with generative AI curiosity.',
    },
    tags: {
      tr: ['togg', 'elektrikli araç', 'otomotiv', 'şarj', 'teknoloji'],
      en: ['togg', 'electric vehicle', 'ev', 'charging', 'automotive', 'technology'],
    },
    sparkline: [30, 34, 33, 41, 52, 47, 45, 76, 84, 62, 49, 44, 39, 42],
    highlightIndex: 8,
    prefill: {
      topic: 'Togg',
      wiki_article: 'Togg',
      language: 'tr',
      geo: 'TR',
      window: '60d',
    },
  },
  {
    id: 'cappadocia-cultural-tourism',
    category: 'culture_city',
    accent: '#0D9488',
    title: {
      tr: 'Kapadokya & Kültür Turizmi',
      en: 'Cappadocia & Cultural Tourism',
    },
    hook: {
      tr: 'Mevsimsel seyahat aramaları ile ansiklopedik kültürel okuma arasındaki ritmi ve gezgin deneyimlerini inceleyin.',
      en: 'Explore seasonal travel attention across Google search and encyclopedic reading alongside traveler discourse.',
    },
    angleBadge: {
      tr: 'Mevsimsel Ritim',
      en: 'Seasonal Rhythm',
    },
    whyItMatters: {
      tr: 'Kültür ve turizm konuları kriz zirvelerinden farklı olarak hafta sonu ve tatil döngüleriyle dalgalanan düzenli örüntüler sergiler.',
      en: 'Unlike breaking crises, cultural tourism exhibits rhythmic weekend and holiday cycles with strong Positive & Experience discourse.',
    },
    patternToWatch: {
      tr: 'Haftalık periyodik dalgalanma, düşük düzenleme patlaması ve söylemde Olumlu & Destek ile Deneyim & Gözlem baskınlığı.',
      en: 'Weekly cyclical rhythm, low Wikipedia revision volatility, and strong Positive & Support plus Experience shares.',
    },
    suggestedComparison: {
      tr: 'İstanbul vakasıyla karşılaştırarak turizm odaklı kararlı ilgi ile haber odaklı ani zirveler arasındaki farkı görün.',
      en: 'Compare with Istanbul to contrast steady cultural travel interest against sudden breaking-news spikes.',
    },
    tags: {
      tr: ['kapadokya', 'turizm', 'kültür', 'seyahat', 'şehir'],
      en: ['cappadocia', 'tourism', 'culture', 'travel', 'heritage'],
    },
    sparkline: [36, 44, 58, 52, 40, 38, 49, 64, 60, 46, 42, 54, 71, 65],
    highlightIndex: 12,
    prefill: {
      topic: 'Kapadokya',
      wiki_article: 'Kapadokya',
      language: 'tr',
      geo: 'TR',
      window: '60d',
    },
  },
  {
    id: 'earthquake-early-warning',
    category: 'science_econ',
    accent: '#EA580C',
    title: {
      tr: 'Deprem Erken Uyarı & Kentsel Direnç',
      en: 'Earthquake Early Warning & Urban Resilience',
    },
    hook: {
      tr: 'Sismik olayların tetiklediği keskin bilgi arayışı patlamalarını ve kamuoyundaki güvenlik endişesi sinyallerini inceleyin.',
      en: 'Examine crisis-driven attention bursts triggered by seismic activity alongside public safety and preparedness concerns.',
    },
    angleBadge: {
      tr: 'Kriz Bilgi Arayışı',
      en: 'Crisis Information-Seeking',
    },
    whyItMatters: {
      tr: 'Afet bilimi ve kentsel direnç konularında sarsıntı anları arama ilgisini saniyeler içinde zirveye taşır; söylemde hem hazırlık soruları hem yapısal eleştiriler belirginleşir.',
      en: 'Seismic events trigger near-instantaneous surges in public attention while discourse combines preparedness questions with structural critiques.',
    },
    patternToWatch: {
      tr: 'Keskin 1–2 günlük Z-skoru sıçramaları, kaynak doğrulanmış haber eşleşmesi ve Endişe & Eleştiri / İhtiyaç & Bilgi Arayışı yoğunluğu.',
      en: 'Sharp 1–2 day high Z-score spikes, dated news corroboration, and elevated Concern & Critique plus Need & Question ratios.',
    },
    suggestedComparison: {
      tr: 'COP31 İklim Zirvesi vakasıyla kıyaslayarak ani kriz ilgisi ile planlı politika zirvelerinin farkını görün.',
      en: 'Compare with COP31 Climate Summit to contrast sudden crisis spikes against scheduled policy events.',
    },
    tags: {
      tr: ['deprem', 'erken uyarı', 'direnç', 'bilim', 'afet', 'ekonomi'],
      en: ['earthquake', 'early warning', 'resilience', 'science', 'seismic', 'preparedness'],
    },
    sparkline: [18, 17, 20, 19, 95, 58, 34, 25, 22, 21, 24, 20, 19, 18],
    highlightIndex: 4,
    prefill: {
      topic: 'Deprem',
      wiki_article: 'Deprem',
      language: 'tr',
      geo: 'TR',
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
      ...item.tags.tr,
      ...item.tags.en,
    ].join(' '));
    return haystack.includes(q);
  });
}

export function caseLive360Href(item: CaseStudyItem): string {
  const params = new URLSearchParams({
    preset: 'unified-360',
    topic: item.prefill.topic,
    wiki: item.prefill.wiki_article,
    lang: item.prefill.language,
    geo: item.prefill.geo,
    window: item.prefill.window,
  });
  return `/research?${params.toString()}`;
}

export const caseGalleryCopy = {
  tr: {
    eyebrow: 'Küratörlü Araştırma Arşivi',
    title: 'Vaka Galerisi',
    subtitle: 'Gerçek dikkat örüntülerini, öncül-ardıl gecikmeleri ve 4 boyutlu Hissiyat dinamiklerini tek tıkla canlı 360° analiz olarak çalıştırın.',
    searchPlaceholder: 'Vaka, konu veya etiket ara… (örn. İstanbul, Formula 1, Togg, deprem)',
    allCategories: 'Tümü',
    runLive: '360° Canlı Analiz Et',
    previewOpen: 'Vaka Rehberi',
    previewClose: 'Rehberi Gizle',
    whyItMatters: 'Neden önemli?',
    patternToWatch: 'Hangi örüntüye bakmalı?',
    suggestedComparison: 'Önerilen karşılaştırma',
    noMatches: 'Aramanızla eşleşen vaka bulunamadı. Filtreleri temizleyip tekrar deneyin.',
    clearFilters: 'Filtreleri temizle',
    resultCount: '{count} vaka gösteriliyor',
    archiveTitle: 'Tarihsel Doğrulama Arşivleri (Pol.is & Civil Comments)',
    archiveIntro: 'Sabit tarihsel doğrulama vakalarını incelemek isterseniz doğrudan açabilirsiniz.',
  },
  en: {
    eyebrow: 'Curated Discovery Archive',
    title: 'Case Study Gallery',
    subtitle: 'Explore real attention dynamics, lead-lag timing, and 4-dimension Hissiyat patterns—launch any case directly as a live 360° study.',
    searchPlaceholder: 'Search cases, topics, or tags… (e.g. Istanbul, Formula 1, Togg, earthquake)',
    allCategories: 'All',
    runLive: 'Run Live 360°',
    previewOpen: 'Case Guide',
    previewClose: 'Hide Guide',
    whyItMatters: 'Why it matters',
    patternToWatch: 'What pattern to look for',
    suggestedComparison: 'Suggested comparison',
    noMatches: 'No curated cases match your search. Try clearing the filters.',
    clearFilters: 'Clear filters',
    resultCount: 'Showing {count} cases',
    archiveTitle: 'Historical Verification Archives (Pol.is & Civil Comments)',
    archiveIntro: 'Open the static historical validation archives directly if needed.',
  },
} as const;
