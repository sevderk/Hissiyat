import type {NlpEngineOption, NlpTelemetry, SegmentProvenance} from './nlp-telemetry.ts';

export type DiscourseSourceId = 'bluesky' | 'mastodon' | 'lemmy' | 'hackernews' | 'wikimedia_talk';
export type HissiyatDimensionId = 'experience' | 'need_question' | 'concern_critique' | 'positive_support';

export type DiscourseScope = {
  source: 'discourse';
  query: string;
  language: 'tr' | 'en';
  ui_locale?: 'tr' | 'en';
  sources: DiscourseSourceId[];
  wiki_title?: string | null;
  nlp_engine?: NlpEngineOption;
  question?: string | null;
};

export type HissiyatDimension = {
  id: HissiyatDimensionId;
  count: number;
  share_percent: number;
};

export type HissiyatProfile = {
  total_analyzed: number;
  multi_label: boolean;
  unclassified_count: number;
  neutral_informational_count?: number;
  neutral_informational_percent?: number;
  dimensions: HissiyatDimension[];
};

export type DiscourseTheme = {
  id: string;
  label: string;
  size: number;
  share_percent: number;
  keywords: string[];
};

export type DiscourseExcerpt = {
  id: string;
  source: DiscourseSourceId;
  published_at: string;
  dimensions: HissiyatDimensionId[];
  provenance?: SegmentProvenance;
  excerpt: string;
};

export type DiscourseSourceStatus = {
  status: string;
  count: number;
  error?: string;
  talk_title?: string;
  page_url?: string;
};

export type DiscourseFilteringFunnel = {
  raw_fetched: number;
  excluded_irrelevant: number;
  excluded_news_bots: number;
  excluded_neural_news: number;
  hidden_low_quality_or_profane?: number;
  human_sample_n: number;
};

export type CollectiveDiscourseSummary = {
  headline: string;
  summary: string;
  key_tensions: string[];
  caveat: string;
  ai_status: 'verified' | 'key_missing' | 'provider_error' | 'fallback';
  model_used: string | null;
};

export type LiveDiscourseResult = {
  query: string;
  language: 'tr' | 'en';
  sources_requested: DiscourseSourceId[];
  sources_active: DiscourseSourceId[];
  sample_size: number;
  editorial_count?: number;
  editorial_separated?: boolean;
  source_counts: Record<string, number>;
  source_status: Record<string, DiscourseSourceStatus>;
  talk_page?: {talk_title?: string; page_url?: string} | null;
  filtering_funnel?: DiscourseFilteringFunnel;
  hidden_low_quality_or_profane?: number;
  low_human_sample?: boolean;
  hissiyat_profile: HissiyatProfile;
  nlp_engine?: string;
  gpu_accelerated?: boolean;
  model_label_tr?: string;
  model_label_en?: string;
  nlp_telemetry?: NlpTelemetry;
  theme_method: string;
  themes: DiscourseTheme[];
  top_keywords: {term: string; doc_count: number}[];
  excerpts: DiscourseExcerpt[];
  editorial_excerpts?: DiscourseExcerpt[];
  excerpts_stripped_on_save: boolean;
  collective_summary?: CollectiveDiscourseSummary | null;
  semantic_curated?: boolean;
  sparse_curated_voices?: boolean;
  caveat: string;
  collected_at: string;
  cached?: boolean;
};

export type DiscourseBriefResponse = {
  mode: 'discourse_brief';
  language: 'tr' | 'en';
  sample_size: number;
  sources_active: DiscourseSourceId[];
  ai_status: 'verified' | 'key_missing' | 'provider_error' | 'insufficient_sample';
  model_used: string | null;
  ai_error: {code: string; http_status: number | null; detail: string; model: string | null; tried_models?: string[]} | null;
  brief: {
    headline: string;
    summary: string;
    dominant_themes: string[];
    caveat: string;
  } | null;
  timing_ms?: {llm_ms: number; total_ms: number};
  cached?: boolean;
};

export function discourseFollowUpHref(topic: string, lang: 'tr' | 'en', wikiTitle?: string): string {
  const params = new URLSearchParams({preset: 'discourse', topic: topic.trim(), lang});
  if (wikiTitle && wikiTitle.trim()) params.set('wiki', wikiTitle.trim());
  return `/research?${params.toString()}`;
}

export function validDiscourseQuery(value: string): boolean {
  if (/\p{C}/u.test(value)) return false;
  const cleaned = value.normalize('NFC').replace(/\s+/g, ' ').trim();
  return cleaned.length >= 2 && cleaned.length <= 120 && /[\p{L}\p{N}]/u.test(cleaned);
}

export const liveDiscourseCopy = {
  tr: {
    badge: 'Çevrim İçi İnsan Söylemi',
    title: 'Çevrim İçi İnsan Söylemi',
    intro: 'Kamuya açık Bluesky, Mastodon, Lemmy ve Hacker News tartışmalarını hedef dil filtresi, 4 boyutlu söylem profili ve temalarla inceleyin.',
    questionLabel: 'Araştırma sorusu (isteğe bağlı)',
    topicLabel: 'Konu veya anahtar sözcük',
    topicPlaceholder: 'Örn. COP31, GTA VI, Spotify Wrapped, İstanbul yağış…',
    languageLabel: 'Söylem dili (sıkı hedef dil filtresi)',
    languages: {tr: 'Türkçe (TR)', en: 'İngilizce (EN)'},
    sourcesLabel: 'Kamuya açık topluluk & sosyal ağ kaynakları',
    editorialGroupLabel: 'Ansiklopedi editör tartışması (isteğe bağlı · ayrı tutulur)',
    editorialGroupHint: 'Etkinleştirildiğinde şablon/biçimlendirme mesajları elenir ve editör notları genel kamuoyu temalarına karıştırılmaz.',
    sources: {
      bluesky: {label: 'Bluesky (Kamuya Açık)', note: 'Anlık kamuya açık gönderiler; @kullanıcı kimlikleri bellek içinde ayıklanır.'},
      mastodon: {label: 'Mastodon (Kamuya Açık Etiket Akışı)', note: 'Açık Mastodon sunucularındaki kamuya açık konu paylaşımları.'},
      lemmy: {label: 'Lemmy (Gönderiler + Yorumlar)', note: 'Herkese açık topluluk gönderileri ve kullanıcı yorumları.'},
      hackernews: {label: 'Hacker News (Yorumlar + Başlıklar)', note: 'Teknoloji, bilim ve gündem tartışmaları (Algolia açık API).'},
      wikimedia_talk: {label: 'Wikipedia Tartışma (Ansiklopedi Editör Notları)', note: 'Maddenin kamuya açık editör tartışma sayfası (CC BY-SA 4.0).'},
    },
    wikiTitleLabel: 'Wikipedia madde başlığı (isteğe bağlı)',
    wikiTitleHelp: 'Boş bırakırsanız konu otomatik olarak en yakın Wikipedia maddesiyle eşleştirilir.',
    privacyNotice: 'Gizlilik kuralı: Türkçe/Unicode dahil tüm @etiketler, e-postalar ve yazar adları bellek içinde silinir. Ham gönderiler hiçbir zaman veritabanına veya Git’e yazılmaz; kaydettiğinizde yalnızca anonim özet sayımları saklanır.',
    run: 'Çevrim İçi Söylemi İncele',
    running: 'Kamuya açık söylem toplanıyor, hedef dil doğrulanıyor ve analiz ediliyor…',
    followUpButton: 'İnsanlar Ne Konuşuyor? (Çevrim İçi Söylem)',
    followUpHint: 'Bu konuda Bluesky, Mastodon, Lemmy ve Hacker News üzerindeki çevrim içi insan söylemini incele',
    defaultQuestion: '“{topic}” hakkında kamuya açık kaynaklarda neler konuşuluyor?',
    sampleHeadline: 'N={count} anonimleştirilmiş paylaşım incelendi.',
    emptyHeadline: 'Seçili kaynaklarda “{topic}” için hedef dilde uygun kamuya açık paylaşım bulunamadı.',
    emptyBody: 'Farklı bir anahtar sözcük, dil seçimi (TR/EN) veya daha geniş kaynak kombinasyonu deneyebilirsiniz.',
    metrics: {
      sample: 'İncelenen paylaşım (N)',
      sources: 'Etkin kaynak',
      themes: 'Saptanan tema',
      language: 'Çalışma dili',
    },
    profileTitle: '4 Boyutlu Söylem Profili',
    profileNote: 'Tek bir yapay duygu puanı yerine çok etiketli 4 boyutlu profil (bir paylaşım birden fazla boyuta girebilir).',
    neutralLabel: 'Nötr / Kararsız & Bilgi',
    neutralNote: 'Açık bir deneyim, soru, eleştiri veya övgü taşımayan sade insan gözlemi, kararsızlık ve bilgi paylaşımları (haber botları N dışında tutulur).',
    funnel: {
      title: 'İnsan Söylemi Süzgeci',
      scanned: '{count} gönderi tarandı',
      newsFiltered: '{count} haber/bot ayıklandı',
      irrelevantFiltered: '{count} ilgisiz/dil dışı elendi',
      humanKept: 'N = {count} gerçek insan yorumu',
      neuralDetail: 'Katman 1 (deterministik): {det} · Katman 2 (Qwen2.5): {neural}',
      lowSampleTitle: 'Düşük gerçek insan yorumu örneklemi',
      lowSampleBody: 'Kamuya açık akışlarda bu konu ağırlıklı olarak haber portalları, skor botları veya ajans başlıklarıyla yer alıyor ({news} otomatik/haber paylaşımı elendi; N = {human} gerçek insan yorumu kaldı). Haber gelişmeleri için AI Olay Dedektifi sekmesine geçebilir veya farklı bir dil/anahtar sözcük deneyebilirsiniz.',
    },
    dimensions: {
      experience: {label: 'Deneyim & Gözlem', note: 'İlk elden kullanım, saha/yarış/gündelik gözlem ve yaşanan tecrübe anlatımları'},
      need_question: {label: 'İhtiyaç & Bilgi Arayışı', note: 'Sorular, merak, öneri/rehber beklentileri ve bilgi arayışı'},
      concern_critique: {label: 'Endişe & Eleştiri', note: 'Sorun bildirimleri, kaza/hata/risk kaygıları ve eleştiriler'},
      positive_support: {label: 'Olumlu & Destek', note: 'Memnuniyet, başarı takdiri, tebrik ve destek ifadeleri'},
    },
    themesTitle: 'Öne Çıkan Temalar ve Anahtar Sözcükler',
    themesEmpty: 'Tema kümesi oluşturmak için yeterli ortak kelime örüntüsü saptanmadı.',
    keywordsTitle: 'En Sık Geçen Anlamlı Sözcükler',
    postCount: '{count} paylaşım',
    aiTitle: 'AI Söylem Özeti (Gemini)',
    aiSubtitle: 'Anonimleştirilmiş tema kümelerini, 4 boyutlu Hissiyat profilini ve ayıklanmış kısa örnekleri 3–4 cümlede özetler.',
    aiButton: 'AI Söylem Özeti Oluştur (Gemini)',
    aiRunning: 'Gemini anonim söylem özetini hazırlıyor…',
    aiKeyMissing: 'Gemini API anahtarı yapılandırılmamış. Yerel backend/.env dosyasına HISSIYAT_GEMINI_API_KEY ekleyip yeniden başlatın.',
    aiInsufficient: 'AI söylem özeti için en az 2 anonimleştirilmiş paylaşım gerekir.',
    aiDominantThemes: 'Öne Çıkan Söylem Başlıkları',
    aiRetry: 'Özeti Yeniden Dene',
    collectiveHeading: 'Kamuoyu Ne Düşünüyor?',
    hiddenProfaneNote: '{count} küfürlü/düşük nitelikli örnek gizlendi',
    sparseVoicesNote: 'Kamuya açık akışta küfürlü/düşük nitelikli ve bot gönderiler elendikten sonra yalnızca sınırlı sayıda nitelikli bireysel yorum kaldı. Yukarıdaki toplu özet taranan tüm örneklemi yansıtır.',
    excerptsTitle: 'Anonimleştirilmiş Kamuoyu Örnekleri ({count})',
    editorialExcerptsTitle: 'Ansiklopedi Editör Tartışması ({count} · Kamuoyu Temalarından Ayrı Tutuldu)',
    editorialSeparatedNote: 'Wikipedia madde tartışmaları ansiklopedi yazım/kaynak notları içerdiğinden genel kamuoyu Hissiyat ve tema sayımlarına karıştırılmamıştır.',
    excerptsPrivacy: 'Tüm Türkçe/Unicode @kullanıcı etiketleri, u/etiketler, e-postalar, bağlantılar ve yazar adları bellek içinde temizlenmiştir.',
    excerptsStrippedTitle: 'Yerel geçmişten açıldı — ham paylaşım metinleri saklanmadı',
    excerptsStrippedBody: 'Gizlilik ilkesi gereği yerel PostgreSQL geçmişine yalnızca anonimleştirilmiş toplu sayımlar, 4 boyutlu Hissiyat profili ve temalar kaydedildi.',
    sourceBreakdownTitle: 'Kaynak Durumu ve Yöntem',
    talkPageLink: 'İncelenen Wikipedia Tartışma sayfası',
    nextPrompt: 'Başka bir konu veya dilde çevrim içi söylem inceleyin.',
    nextLink: 'Yeni Çevrim İçi Söylem Çalışması',
    errors: {
      invalid_query: 'En az 2 karakterlik geçerli bir konu veya anahtar sözcük girin.',
      no_sources: 'En az bir kamuya açık söylem kaynağı seçin.',
    },
    sourceNames: {
      bluesky: 'Bluesky',
      mastodon: 'Mastodon',
      lemmy: 'Lemmy',
      hackernews: 'Hacker News',
      wikimedia_talk: 'Wikipedia Tartışma (Editör)',
    },
    statusLabels: {
      ok: 'Veri alındı',
      empty: 'Eşleşme yok',
      no_talk_page: 'Tartışma sayfası yok',
      editorial_filtered: 'Şablon/eski editör notu elendi',
      auth_required: 'Sağlayıcı kimlik doğrulaması istedi',
      error: 'Bağlantı hatası',
    },
  },
  en: {
    badge: 'Online Human Discourse',
    title: 'Online Human Discourse',
    intro: 'Collect transient public discourse from Bluesky, Mastodon, Lemmy, and Hacker News with strict target-language filtering, a 4-dimension discourse profile, and theme clustering.',
    questionLabel: 'Research question (optional)',
    topicLabel: 'Topic or keyword',
    topicPlaceholder: 'E.g. GTA VI, Spotify Wrapped, COP31, EU AI Act…',
    languageLabel: 'Discourse language (strict target-language filter)',
    languages: {tr: 'Turkish (TR)', en: 'English (EN)'},
    sourcesLabel: 'Public community & social sources',
    editorialGroupLabel: 'Encyclopedia editorial talk (optional · kept separate)',
    editorialGroupHint: 'When enabled, wiki housekeeping templates are filtered out and editorial notes are kept separate from general public themes.',
    sources: {
      bluesky: {label: 'Bluesky (Public)', note: 'Live public posts; handles and direct identifiers are scrubbed in memory.'},
      mastodon: {label: 'Mastodon (Public Hashtag Timelines)', note: 'Public topic posts across open Mastodon instances.'},
      lemmy: {label: 'Lemmy (Posts + Comments)', note: 'Public community posts and discussion comments.'},
      hackernews: {label: 'Hacker News (Comments + Stories)', note: 'Public tech, science, and world discussions via Algolia API.'},
      wikimedia_talk: {label: 'Wikipedia Talk (Editorial Notes)', note: 'Public article discussion page in the selected edition (CC BY-SA 4.0).'},
    },
    wikiTitleLabel: 'Wikipedia article title (optional)',
    wikiTitleHelp: 'If left blank, the topic is automatically matched to the closest Wikipedia article.',
    privacyNotice: 'Privacy boundary: All Unicode @handles, u/pings, emails, and author identifiers are stripped in memory. Raw third-party posts are never written to PostgreSQL or Git; saving stores anonymized aggregates only.',
    run: 'Analyze Online Discourse',
    running: 'Collecting public discourse, verifying target language, and analyzing…',
    followUpButton: 'What Are People Saying? (Online Human Discourse)',
    followUpHint: 'Inspect online human discourse across Bluesky, Mastodon, Lemmy, and Hacker News for this topic',
    defaultQuestion: 'What are people publicly discussing about “{topic}”?',
    sampleHeadline: 'Analyzed N={count} anonymized public posts.',
    emptyHeadline: 'No matching public posts in the target language were found for “{topic}” across the selected sources.',
    emptyBody: 'Try a broader keyword, switch between TR and EN, or enable additional public sources.',
    metrics: {
      sample: 'Analyzed posts (N)',
      sources: 'Active sources',
      themes: 'Extracted themes',
      language: 'Study language',
    },
    profileTitle: '4-Dimension Discourse Profile',
    profileNote: 'Multi-label 4-dimension profile instead of a single synthetic sentiment score (one post can match multiple dimensions).',
    neutralLabel: 'Neutral / Mixed & Info',
    neutralNote: 'Plain observations, mixed/undecided remarks, or informational posts without explicit experience, inquiry, critique, or praise (news wires and bots are excluded from N).',
    funnel: {
      title: 'Human-Only Discourse Funnel',
      scanned: '{count} posts scanned',
      newsFiltered: '{count} news/bots filtered',
      irrelevantFiltered: '{count} off-topic/non-target excluded',
      humanKept: 'N = {count} authentic human posts',
      neuralDetail: 'Layer 1 (deterministic): {det} · Layer 2 (Qwen2.5): {neural}',
      lowSampleTitle: 'Low authentic human commentary sample',
      lowSampleBody: 'Public feeds for this topic are currently dominated by news portals, match bots, or wire headlines ({news} automated/news posts filtered out; N = {human} human comments remained). Check AI Event Detective for dated news coverage, or try switching language/keywords.',
    },
    dimensions: {
      experience: {label: 'Experience & Observation', note: 'First-hand usage, live observation, or lived experience accounts'},
      need_question: {label: 'Need & Question', note: 'Questions, curiosity, advice requests, and information seeking'},
      concern_critique: {label: 'Concern & Critique', note: 'Friction reports, incidents, worries, risks, and critical remarks'},
      positive_support: {label: 'Positive & Support', note: 'Appreciation, praise, achievement recognition, and support'},
    },
    themesTitle: 'Extracted Themes & Keywords',
    themesEmpty: 'Not enough shared lexical structure to form distinct theme clusters.',
    keywordsTitle: 'Top Meaningful Terms',
    postCount: '{count} posts',
    aiTitle: 'AI Discourse Brief (Gemini)',
    aiSubtitle: 'Synthesizes anonymized theme clusters, 4-dimension counts, and scrubbed excerpts into a concise 3–4 sentence summary.',
    aiButton: 'Generate AI Discourse Brief (Gemini)',
    aiRunning: 'Gemini is synthesizing the anonymized discourse brief…',
    aiKeyMissing: 'Gemini API key is not configured. Add HISSIYAT_GEMINI_API_KEY to your local backend/.env file and restart.',
    aiInsufficient: 'At least 2 anonymized posts are required to generate an AI discourse brief.',
    aiDominantThemes: 'Dominant Discourse Themes',
    aiRetry: 'Retry Brief',
    collectiveHeading: 'What Is the Public Saying?',
    hiddenProfaneNote: '{count} profane/low-quality excerpts hidden',
    sparseVoicesNote: 'After filtering bots and low-quality or profane posts, only a limited number of substantive public comments remained. The collective summary above reflects the full analyzed sample.',
    excerptsTitle: 'Anonymized Public Excerpts ({count})',
    editorialExcerptsTitle: 'Encyclopedia Editorial Talk ({count} · Kept Separate from Public Themes)',
    editorialSeparatedNote: 'Wikipedia Talk discussions focus on article editing and sourcing, so they are kept separate from public Hissiyat and theme counts.',
    excerptsPrivacy: 'All Unicode @handles, u/pings, emails, URLs, and author names are stripped in memory.',
    excerptsStrippedTitle: 'Reopened from local history — raw excerpts were not stored',
    excerptsStrippedBody: 'By design, saving to local PostgreSQL keeps only anonymized aggregate counts, the 4-dimension Hissiyat profile, and extracted themes.',
    sourceBreakdownTitle: 'Source Status & Method',
    talkPageLink: 'Inspected Wikipedia Talk page',
    nextPrompt: 'Explore online human discourse on another topic or language.',
    nextLink: 'New Online Discourse Study',
    errors: {
      invalid_query: 'Enter a valid topic or keyword of at least 2 characters.',
      no_sources: 'Select at least one public discourse source.',
    },
    sourceNames: {
      bluesky: 'Bluesky',
      mastodon: 'Mastodon',
      lemmy: 'Lemmy',
      hackernews: 'Hacker News',
      wikimedia_talk: 'Wikipedia Talk (Editorial)',
    },
    statusLabels: {
      ok: 'Collected',
      empty: 'No matches',
      no_talk_page: 'No Talk page',
      editorial_filtered: 'Templates/stale meta filtered',
      auth_required: 'Auth required by provider',
      error: 'Connection error',
    },
  },
} as const;
