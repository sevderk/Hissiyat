export type TranslateExcerptsResponse = {
  target_locale: 'tr' | 'en';
  translations: string[];
  ai_status: 'verified' | 'key_missing' | 'provider_error';
  model_used: string | null;
  error: {code: string; detail?: string; http_status?: number; model?: string} | null;
  privacy_mode: 'ram_only';
  cached: boolean;
};

const EN_MARKER_RE = /\b(?:the|and|with|this|that|from|have|would|about|they|their|what|just|because|really|still|should|could|people|think)\b/gi;
const TR_DIACRITIC_RE = /[ğşçıİĞŞÇ]/;
const TR_WORD_RE = /\b(?:bir|ve|için|olarak|çok|ama|değil|hakkında|gibi|daha|olan|kadar|nasıl|bence|gerçekten|şimdi)\b/gi;

export function needsExcerptTranslation(
  texts: readonly string[],
  uiLocale: 'tr' | 'en',
  declaredLang?: 'tr' | 'en' | null,
): boolean {
  const nonEmpty = texts.map(t => t.trim()).filter(Boolean);
  if (nonEmpty.length === 0) return false;
  if (declaredLang && declaredLang !== uiLocale) return true;

  for (const text of nonEmpty.slice(0, 15)) {
    if (uiLocale === 'tr') {
      const enHits = text.match(EN_MARKER_RE)?.length ?? 0;
      if (enHits >= 2 && !TR_DIACRITIC_RE.test(text)) return true;
    } else {
      const trHits = text.match(TR_WORD_RE)?.length ?? 0;
      if (TR_DIACRITIC_RE.test(text) || trHits >= 2) return true;
    }
  }
  return false;
}

export const excerptTranslateCopy = {
  tr: {
    translateBtn: '🌐 Türkçeye Çevir',
    showOriginalBtn: 'Orijinali Göster',
    translating: 'Çevriliyor…',
    translatedTag: 'Çevrildi',
    keyMissing: 'Anlık çeviri için yerel Gemini API anahtarı yapılandırılmalıdır.',
    failed: 'Çeviri şu anda tamamlanamadı.',
  },
  en: {
    translateBtn: '🌐 Translate to English',
    showOriginalBtn: 'Show Original',
    translating: 'Translating…',
    translatedTag: 'Translated',
    keyMissing: 'Configure a local Gemini API key to enable on-demand translation.',
    failed: 'Translation could not be completed right now.',
  },
} as const;
