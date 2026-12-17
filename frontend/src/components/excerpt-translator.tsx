'use client';

import {useCallback, useMemo, useState} from 'react';
import {
  excerptTranslateCopy,
  needsExcerptTranslation,
  type TranslateExcerptsResponse,
} from '@/lib/excerpt-translate';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError} from '@/lib/research-workspace';

export type ExcerptTranslationState = {
  shouldShow: boolean;
  showingTranslated: boolean;
  busy: boolean;
  error: string;
  keyMissing: boolean;
  translatedTag: string;
  toggle: () => Promise<void>;
  getText: (index: number, original: string) => {text: string; isTranslated: boolean};
};

export function useExcerptTranslation({
  texts,
  uiLocale,
  declaredLang,
}: {
  texts: readonly string[];
  uiLocale: 'tr' | 'en';
  declaredLang?: 'tr' | 'en' | null;
}): ExcerptTranslationState {
  const capped = useMemo(() => texts.slice(0, 15), [texts]);
  const fingerprint = useMemo(() => `${uiLocale}::${capped.join('\u241e')}`, [uiLocale, capped]);

  const [cache, setCache] = useState<Record<string, string[]>>({});
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [keyMissing, setKeyMissing] = useState(false);

  const shouldShow = useMemo(
    () => needsExcerptTranslation(capped, uiLocale, declaredLang),
    [capped, uiLocale, declaredLang],
  );
  const cachedTranslations = cache[fingerprint];
  const showingTranslated = activeKey === fingerprint && Boolean(cachedTranslations);

  const toggle = useCallback(async () => {
    setError('');
    setKeyMissing(false);
    if (showingTranslated) {
      setActiveKey(null);
      return;
    }
    if (cachedTranslations) {
      setActiveKey(fingerprint);
      return;
    }
    if (capped.length === 0 || busy) return;
    setBusy(true);
    try {
      const res = await workspaceRequest<TranslateExcerptsResponse>('translate-excerpts', {
        method: 'POST',
        data: {
          texts: capped.map(t => t.slice(0, 400)),
          target_locale: uiLocale,
        },
        signal: AbortSignal.timeout(32000),
      });
      if (res.ai_status === 'verified' && res.translations.length === capped.length) {
        setCache(prev => ({...prev, [fingerprint]: res.translations}));
        setActiveKey(fingerprint);
      } else if (res.ai_status === 'key_missing') {
        setKeyMissing(true);
      } else {
        setError(res.error?.code ? workspaceMessage(workspaceCopy[uiLocale], res.error.code) : excerptTranslateCopy[uiLocale].failed);
      }
    } catch (failure) {
      setError(
        failure instanceof WorkspaceError
          ? workspaceMessage(workspaceCopy[uiLocale], failure.message)
          : excerptTranslateCopy[uiLocale].failed,
      );
    } finally {
      setBusy(false);
    }
  }, [busy, cachedTranslations, capped, fingerprint, showingTranslated, uiLocale]);

  const getText = useCallback(
    (index: number, original: string) => {
      if (showingTranslated && cachedTranslations && typeof cachedTranslations[index] === 'string' && cachedTranslations[index].trim()) {
        return {text: cachedTranslations[index], isTranslated: true};
      }
      return {text: original, isTranslated: false};
    },
    [cachedTranslations, showingTranslated],
  );

  return {
    shouldShow,
    showingTranslated,
    busy,
    error,
    keyMissing,
    translatedTag: excerptTranslateCopy[uiLocale].translatedTag,
    toggle,
    getText,
  };
}

export function ExcerptTranslateControl({
  state,
  uiLocale,
}: {
  state: ExcerptTranslationState;
  uiLocale: 'tr' | 'en';
}) {
  if (!state.shouldShow) return null;
  const copy = excerptTranslateCopy[uiLocale];
  return (
    <div className="excerpt-translate-wrap no-print">
      <button
        type="button"
        className={state.showingTranslated ? 'excerpt-translate-btn is-active' : 'excerpt-translate-btn'}
        disabled={state.busy}
        aria-pressed={state.showingTranslated}
        onClick={() => void state.toggle()}
      >
        <svg className="ui-inline-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9.5" />
          <path d="M2.5 12h19" />
          <path d="M12 2.5a14.5 14.5 0 0 1 0 19 14.5 14.5 0 0 1 0-19Z" />
        </svg>
        <span>{state.busy ? copy.translating : state.showingTranslated ? copy.showOriginalBtn : copy.translateBtn}</span>
      </button>
      {state.keyMissing && <span className="excerpt-translate-note">{copy.keyMissing}</span>}
      {state.error && <span className="excerpt-translate-err" role="alert">{state.error}</span>}
    </div>
  );
}
