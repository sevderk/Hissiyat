import type {DiscourseTheme, HissiyatDimensionId, HissiyatProfile} from './live-discourse.ts';
import type {NlpTelemetry, SegmentProvenance} from './nlp-telemetry.ts';

export type TextLabFormat = 'paste' | 'txt' | 'md' | 'csv' | 'pdf';
export type TextLabSegmentation = 'article' | 'corpus';

export type TextLabScope = {
  source: 'text_lab';
  title: string;
  language: 'tr' | 'en';
  segmentation: TextLabSegmentation;
  input_mode: TextLabFormat;
  csv_column?: string | null;
  nlp_engine?: string;
};

export type TextLabFlowBin = {
  bin_index: number;
  label_tr: string;
  label_en: string;
  start_pct: number;
  end_pct: number;
  segment_count: number;
  signal_density_pct: number;
  counts: {
    experience: number;
    need_question: number;
    concern_critique: number;
    positive_support: number;
    neutral_informational: number;
  };
  shares: {
    experience: number;
    need_question: number;
    concern_critique: number;
    positive_support: number;
    neutral_informational: number;
  };
};

export type TextLabSegment = {
  id: string;
  index: number;
  pos_pct: number;
  dimensions: HissiyatDimensionId[];
  provenance?: SegmentProvenance;
  text: string;
};

export type TextLabResult = {
  title: string;
  input_mode: TextLabFormat;
  segmentation: TextLabSegmentation;
  language: 'tr' | 'en';
  language_auto_detected: boolean;
  csv_column: string | null;
  truncated: boolean;
  nlp_engine: string;
  gpu_accelerated: boolean;
  model_label_tr: string;
  model_label_en: string;
  nlp_telemetry?: NlpTelemetry;
  segment_count: number;
  word_count: number;
  estimated_reading_minutes: number;
  signal_density_pct: number;
  dominant_dimension: {
    id: HissiyatDimensionId | 'neutral_informational';
    count: number;
    share_percent: number;
  } | null;
  hissiyat_profile: HissiyatProfile;
  flow_bins: TextLabFlowBin[];
  theme_method: string;
  themes: DiscourseTheme[];
  top_keywords: {term: string; doc_count: number}[];
  segments: TextLabSegment[];
  excerpts_stripped_on_save: boolean;
  caveat: string;
  collected_at: string;
};

export type TextLabBriefResponse = {
  mode: 'text_brief';
  language: 'tr' | 'en';
  segment_count: number;
  nlp_engine: string;
  ai_status: 'verified' | 'key_missing' | 'provider_error' | 'insufficient_sample';
  model_used: string | null;
  ai_error: {code: string; http_status: number | null; detail: string; model: string | null} | null;
  brief: {
    headline: string;
    summary: string;
    dominant_themes: string[];
    caveat: string;
  } | null;
  timing_ms?: {llm_ms: number; total_ms: number};
  cached?: boolean;
};

export type TextLabSamplePreset = {
  id: 'tr_article' | 'en_corpus';
  language: 'tr' | 'en';
  segmentation: 'article' | 'corpus';
  buttonLabel: {tr: string; en: string};
  title: string;
  text: string;
};

export const TEXT_LAB_MAX_FILE_BYTES = 5 * 1024 * 1024;
export const TEXT_LAB_MAX_CHARS = 150_000;

export const TEXT_LAB_SAMPLES: readonly TextLabSamplePreset[] = [
  {
    id: 'tr_article',
    language: 'tr',
    segmentation: 'article',
    buttonLabel: {
      tr: 'Örnek 1: Türkçe Makale (Elektrikli Ulaşım)',
      en: 'Sample 1: Turkish Article (Electric Transit)',
    },
    title: 'Büyükşehirlerde Elektrikli Toplu Taşıma ve Şarj Altyapısı Dönüşümü',
    text: [
      'Büyükşehirlerde elektrikli otobüs filoları son iki yılda hızla genişledi. Bu dönüşümü yakından izledim ve yeni hatlarda yolculuk deneyiminin belirgin biçimde sessizleştiğini bizzat gördüm.',
      'Yolcuların önemli bir bölümü sessiz sürüş ve düşük emisyon nedeniyle projeyi destekliyor; temiz ulaşım politikası gerçekten harika ve umut verici bir adım olarak değerlendiriliyor.',
      'Bununla birlikte yoğun saatlerde şarj istasyonu yetersizliği ciddi bir sorun oluşturuyor. Seferlerde gecikme yaşanması ve yetersiz bakım bütçesi konusunda kamuoyunda belirgin bir endişe var.',
      'Belediyeler ve enerji dağıtım şirketleri şebeke yükünü nasıl dengeleyecek? Acaba gece tarifesiyle hızlı şarj noktaları ne zaman tüm ilçelere yayılacak ve yerel üretim teşvikleri nasıl şekillenecek?',
      'Saha mühendisleriyle yaptığım görüşmelerde batarya soğutma sistemlerini bizzat test ettim; yaz sıcağında menzil kaybını azaltan yeni yazılım güncellemesi gerçekten etkileyici sonuç verdi.',
      'Yine de kırsal hatlar ve çevre ilçeler için bütçe kısıtı hâlâ büyük bir risk taşıyor. Maliyet artışları ve yedek parça tedarikindeki aksaklıklar sıkça eleştiriliyor.',
      'Sonuç olarak uzun vadeli şehir planlamasında güneş enerjili depo istasyonları örnek bir model sunuyor. Yolcuların önerilerini dinleyen şeffaf bir yatırım takvimi güveni artıracak ve dönüşümü başarıya ulaştıracaktır.',
    ].join('\n\n'),
  },
  {
    id: 'en_corpus',
    language: 'en',
    segmentation: 'corpus',
    buttonLabel: {
      tr: 'Örnek 2: İngilizce Anket/Geri Bildirim Derlemesi',
      en: 'Sample 2: English Product & Research Corpus',
    },
    title: 'Open-Source Local AI Workspace User Feedback Corpus',
    text: [
      'I tried the new offline workspace on my laptop yesterday and the response speed was awesome.',
      'Does anyone know how to configure the CSV delimiter for European semicolon exports?',
      'I am worried that large PDF files with scanned tables might fail silently without clear feedback.',
      'We have been using the bilingual topic clustering in our graduate seminar and it has been genuinely helpful.',
      'The dark observatory theme looks brilliant, especially when reviewing long charts late at night.',
      'Unfortunately the memory usage spikes when loading multiple exports, which is frustrating on older machines.',
      'Could someone share tips on comparing two saved studies side by side in the history view?',
      'Personally I noticed that stripping handles and emails in RAM makes faculty ethics approval much smoother.',
      'I am curious whether the local GPU classifier will preserve the exact same four Hissiyat dimensions.',
      'The Markdown briefing export is fantastic and well done — it saved us hours preparing our seminar appendix.',
      'There is still a concerning gap when short social media comments mix two languages in one sentence.',
      'We tested the print-to-PDF layout in Chrome and every tab printed cleanly on crisp white pages.',
    ].join('\n'),
  },
] as const;

export const FLOW_DIMENSION_META = [
  {id: 'experience', color: '#38BDF8', tr: 'Deneyim & Gözlem', en: 'Experience'},
  {id: 'need_question', color: '#FBBF24', tr: 'İhtiyaç & Soru', en: 'Need & Question'},
  {id: 'concern_critique', color: '#FB7185', tr: 'Endişe & Eleştiri', en: 'Concern & Critique'},
  {id: 'positive_support', color: '#34D399', tr: 'Olumlu & Destek', en: 'Positive & Support'},
  {id: 'neutral_informational', color: '#64748B', tr: 'Nötr / Kararsız & Bilgi', en: 'Neutral / Mixed & Info'},
] as const;

export type FlowChartColumn = {
  binIndex: number;
  labelTr: string;
  labelEn: string;
  x: number;
  width: number;
  segmentCount: number;
  signalDensityPct: number;
  startPct: number;
  endPct: number;
  stacks: {
    id: (typeof FLOW_DIMENSION_META)[number]['id'];
    color: string;
    share: number;
    count: number;
    y: number;
    height: number;
  }[];
};

export const FLOW_CHART_VIEWBOX = {width: 760, height: 220, padLeft: 38, padRight: 18, padTop: 18, padBottom: 34};

/** Pure SVG layout geometry for the Hissiyat Progression Arc / Stacked Flow Chart. */
export function buildFlowChartColumns(flowBins: TextLabFlowBin[]): FlowChartColumn[] {
  if (!flowBins.length) return [];
  const {width, height, padLeft, padRight, padTop, padBottom} = FLOW_CHART_VIEWBOX;
  const innerW = width - padLeft - padRight;
  const innerH = height - padTop - padBottom;
  const n = flowBins.length;
  const slotW = innerW / n;
  const barW = Math.max(18, Math.min(52, slotW * 0.68));

  return flowBins.map((bin, idx) => {
    const x = padLeft + idx * slotW + (slotW - barW) / 2;
    let cursorY = padTop + innerH;
    const stacks = FLOW_DIMENSION_META.map(meta => {
      const share = Math.max(0, Math.min(100, Number(bin.shares[meta.id] ?? 0)));
      const count = Number(bin.counts[meta.id] ?? 0);
      const segH = (share / 100) * innerH;
      const y = cursorY - segH;
      cursorY = y;
      return {
        id: meta.id,
        color: meta.color,
        share,
        count,
        y: Number(y.toFixed(2)),
        height: Number(segH.toFixed(2)),
      };
    });
    return {
      binIndex: bin.bin_index,
      labelTr: bin.label_tr,
      labelEn: bin.label_en,
      x: Number(x.toFixed(2)),
      width: Number(barW.toFixed(2)),
      segmentCount: bin.segment_count,
      signalDensityPct: bin.signal_density_pct,
      startPct: bin.start_pct,
      endPct: bin.end_pct,
      stacks,
    };
  });
}

export const textLabCopy = {
  tr: {
    badge: 'Metin & Makale Labı',
    eyebrow: 'METİN & MAKALE ÖRÜNTÜ LABORATUVARI',
    title: 'Metin & Makale Laboratuvarı',
    subtitle: 'Makale, rapor, anket yanıtı veya doküman yükleyin (.txt, .md, .csv, .pdf) ya da metin yapıştırın. Hissiyat akışını, 4 boyutlu dağılımı, temaları ve AI sentezini anında inceleyin.',
    titleLabel: 'Çalışma Başlığı (isteğe bağlı)',
    titlePlaceholder: 'Boş bırakılırsa dosya adından veya ilk başlıktan otomatik alınır',
    langLabel: 'Dil',
    langAuto: 'Otomatik Algıla',
    langTr: 'Türkçe (TR)',
    langEn: 'İngilizce (EN)',
    segLabel: 'Bölümleme Modu',
    segAuto: 'Otomatik',
    segArticle: 'Makale Paragrafları',
    segCorpus: 'Satır / Anket Listesi',
    csvColLabel: 'CSV Metin Sütunu (isteğe bağlı)',
    csvColPlaceholder: 'Boş bırakılırsa ana metin sütunu otomatik seçilir',
    uploadLabel: 'Dosya Yükle (.txt, .md, .csv, .pdf · maks 5 MB)',
    uploadDropHint: 'Dosyayı buraya sürükleyip bırakın veya bilgisayarınızdan seçin',
    uploadChoose: 'Dosya Seç',
    uploadClear: 'Dosyayı Kaldır',
    pasteLabel: 'Veya Metni Doğrudan Yapıştırın (maks 150.000 karakter)',
    pastePlaceholder: 'Bir makale, araştırma notları, görüşme dökümü veya satır satır anket yanıtlarını buraya yapıştırın…',
    samplesLabel: '1 Tıkla Örnek Metinle Dene:',
    runButton: 'Metni Analiz Et',
    running: 'Metin PII filtresinden geçiriliyor, Hissiyat akışı ve temalar hesaplanıyor…',
    privacyNote: 'Ham belgeler ve segmentler yalnızca geçici RAM içinde işlenir; PII anında temizlenir ve PostgreSQL’e ya da dışa aktarımlara ham metin yazılmaz.',
    formatLabels: {
      paste: 'Yapıştırılan Metin',
      txt: 'TXT Dosyası',
      md: 'Markdown (.md)',
      csv: 'CSV Tablosu',
      pdf: 'PDF Belgesi',
    },
    segLabels: {
      article: 'Makale Akışı',
      corpus: 'Derlem / Anket',
    },
    kpiSegments: 'Segment (N)',
    kpiWords: 'Kelime / Okuma',
    kpiDensity: 'Sinyal Yoğunluğu',
    kpiDominant: 'Baskın Hissiyat',
    kpiThemes: 'Saptanan Tema',
    minUnit: 'dk',
    wordsUnit: 'kelime',
    truncatedNote: 'Belge 150.000 karakter / 600 segment güvenlik sınırına göre kırpıldı.',
    tabs: {
      overview: 'Genel Bakış & Akış',
      themes: 'Temalar & AI Sentez',
      segments: 'Anonim Segmentler',
    },
    flowTitle: 'Metin Boyunca Hissiyat Akışı (Başlangıç → Bitiş)',
    flowSubtitle: 'Her sütun belgenin veya derlemenin ilgili bölümündeki Hissiyat ton dağılımını gösterir. Ayrıntı için sütunların üzerine gelin.',
    flowHoverHint: 'Bölüm ayrıntısını görmek için bir sütunun üzerine gelin veya odaklanın.',
    hissiyatTitle: '4 Boyutlu Söylem Profili',
    themesTitle: 'Baskın Tema Kümeleri (TF-IDF / NMF)',
    keywordsTitle: 'Öne Çıkan Anlamlı Anahtar Sözcükler',
    aiTitle: 'AI Metin & Makale Sentezi (Gemini)',
    aiSubtitle: 'Tema kümelerini, metin içi akışı ve anonimleştirilmiş örnek segmentleri doğal araştırma Türkçesiyle özetler.',
    aiButton: 'AI Metin Sentezi Oluştur',
    aiRunning: 'Gemini metin sentezini hazırlıyor…',
    aiKeyMissing: 'AI metin sentezi için backend/.env dosyasına HISSIYAT_GEMINI_API_KEY ekleyin.',
    aiInsufficient: 'AI sentezi için yeterli segment bulunamadı.',
    segmentsTitle: 'PII Temizlenmiş Segmentler (Yalnızca Geçici RAM)',
    segmentsPrivacy: 'E-postalar, @kullanıcı adları, telefonlar ve bağlantılar belleğe alındığı anda silindi.',
    segmentsStrippedTitle: 'Kalıcı Gizlilik Koruması Aktif',
    segmentsStrippedBody: 'Bu çalışma PostgreSQL geçmişine kaydedilirken tüm ham segmentler otomatik olarak silindi; yalnızca toplulaştırılmış Hissiyat metrikleri, akış profili ve temalar saklandı.',
    filterAll: 'Tümü',
    filterNeutral: 'Nötr',
    noFilterMatches: 'Bu Hissiyat filtresine uyan segment bulunamadı.',
    infoSummary: 'Metodoloji ve gizlilik sınırları',
    fileTooLarge: 'Seçilen dosya 5 MB sınırını aşıyor.',
  },
  en: {
    badge: 'Text & Article Lab',
    eyebrow: 'TEXT & ARTICLE PATTERN LAB',
    title: 'Text & Article Pattern Lab',
    subtitle: 'Upload an article, report, survey export (.txt, .md, .csv, .pdf) or paste text directly. Inspect Hissiyat progression flow, 4-dimension signals, theme clusters, and AI synthesis.',
    titleLabel: 'Study Title (optional)',
    titlePlaceholder: 'Auto-named from filename or opening heading if left blank',
    langLabel: 'Language',
    langAuto: 'Auto-Detect',
    langTr: 'Turkish (TR)',
    langEn: 'English (EN)',
    segLabel: 'Segmentation Mode',
    segAuto: 'Auto',
    segArticle: 'Article Paragraphs',
    segCorpus: 'Line / Survey Corpus',
    csvColLabel: 'CSV Text Column (optional)',
    csvColPlaceholder: 'Auto-detects the main text column if left blank',
    uploadLabel: 'Upload File (.txt, .md, .csv, .pdf · max 5 MB)',
    uploadDropHint: 'Drag and drop a file here, or choose one from your computer',
    uploadChoose: 'Choose File',
    uploadClear: 'Remove File',
    pasteLabel: 'Or Paste Text Directly (max 150,000 chars)',
    pastePlaceholder: 'Paste an article, essay, interview transcript, research notes, or line-by-line survey responses here…',
    samplesLabel: 'Try 1-Click Sample Text:',
    runButton: 'Analyze Text',
    running: 'Scrubbing PII in RAM, computing Hissiyat progression flow and theme clusters…',
    privacyNote: 'Raw documents and segments are processed strictly in volatile RAM; PII is scrubbed immediately and raw text is never saved to PostgreSQL or exports.',
    formatLabels: {
      paste: 'Pasted Text',
      txt: 'TXT File',
      md: 'Markdown (.md)',
      csv: 'CSV Table',
      pdf: 'PDF Document',
    },
    segLabels: {
      article: 'Article Flow',
      corpus: 'Corpus / Survey',
    },
    kpiSegments: 'Segments (N)',
    kpiWords: 'Words / Read Time',
    kpiDensity: 'Signal Density',
    kpiDominant: 'Dominant Hissiyat',
    kpiThemes: 'Themes Detected',
    minUnit: 'min',
    wordsUnit: 'words',
    truncatedNote: 'Document was capped at the 150,000-character / 600-segment safety limit.',
    tabs: {
      overview: 'Overview & Flow',
      themes: 'Themes & AI Synthesis',
      segments: 'Anonymized Segments',
    },
    flowTitle: 'Hissiyat Progression Flow (Beginning → End)',
    flowSubtitle: 'Each bar shows how Experience, Need, Concern, Support, and Neutral signals shift across sections of the document or corpus. Hover any column to inspect.',
    flowHoverHint: 'Hover or focus any section bar above to inspect exact counts.',
    hissiyatTitle: '4-Dimension Discourse Profile',
    themesTitle: 'Dominant Theme Clusters (TF-IDF / NMF)',
    keywordsTitle: 'Top Meaningful Keywords',
    aiTitle: 'AI Text & Article Synthesis (Gemini)',
    aiSubtitle: 'Synthesizes theme clusters, tonal progression, and anonymized segment excerpts into sharp editorial prose.',
    aiButton: 'Generate AI Text Synthesis',
    aiRunning: 'Gemini is synthesizing the text…',
    aiKeyMissing: 'Add HISSIYAT_GEMINI_API_KEY to local backend/.env to enable AI text synthesis.',
    aiInsufficient: 'Too few segments to generate an AI synthesis.',
    segmentsTitle: 'PII-Scrubbed Segments (Volatile RAM Only)',
    segmentsPrivacy: 'Emails, @handles, phone numbers, and URLs were scrubbed immediately in memory.',
    segmentsStrippedTitle: 'Privacy Stripped-on-Save Active',
    segmentsStrippedBody: 'All raw segments were automatically stripped when this study was saved to PostgreSQL; only anonymized Hissiyat aggregates, progression flow, and themes were persisted.',
    filterAll: 'All',
    filterNeutral: 'Neutral',
    noFilterMatches: 'No segments match this Hissiyat filter.',
    infoSummary: 'Methodology and privacy boundaries',
    fileTooLarge: 'Selected file exceeds the 5 MB upload limit.',
  },
} as const;
