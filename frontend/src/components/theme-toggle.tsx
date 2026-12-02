'use client';

import {useEffect, useSyncExternalStore} from 'react';
import {useLocale} from 'next-intl';

const STORAGE_KEY = 'hissiyat.theme';
const COOKIE_NAME = 'hissiyat_theme';
const EVENT_NAME = 'hissiyat-theme-change';

function writeThemeCookie(theme: 'dark' | 'light') {
  document.cookie = `${COOKIE_NAME}=${theme}; path=/; max-age=31536000; samesite=lax`;
}

function subscribe(callback: () => void) {
  window.addEventListener(EVENT_NAME, callback);
  window.addEventListener('storage', callback);
  return () => {
    window.removeEventListener(EVENT_NAME, callback);
    window.removeEventListener('storage', callback);
  };
}

function getThemeSnapshot(): 'dark' | 'light' {
  if (typeof document === 'undefined') return 'dark';
  return document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
}

export function ThemeToggle({initialTheme = 'dark'}: {initialTheme?: 'dark' | 'light'}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const theme = useSyncExternalStore(subscribe, getThemeSnapshot, () => initialTheme);

  // Sync any pre-existing localStorage preference into the SSR cookie & DOM attribute once on mount.
  useEffect(() => {
    try {
      const hasCookie = document.cookie.split(';').some(part => part.trim().startsWith(`${COOKIE_NAME}=`));
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (!hasCookie && (saved === 'light' || saved === 'dark')) {
        document.documentElement.dataset.theme = saved;
        writeThemeCookie(saved);
        window.dispatchEvent(new Event(EVENT_NAME));
      } else {
        const current = getThemeSnapshot();
        window.localStorage.setItem(STORAGE_KEY, current);
        if (!hasCookie) writeThemeCookie(current);
      }
    } catch {
      /* Storage may be restricted in private windows. */
    }
  }, []);

  function toggle() {
    const next = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    writeThemeCookie(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* Storage may be restricted in private windows. */
    }
    window.dispatchEvent(new Event(EVENT_NAME));
  }

  const label = theme === 'dark'
    ? (locale === 'tr' ? 'Açık tema' : 'Light')
    : (locale === 'tr' ? 'Koyu tema' : 'Dark');
  const aria = theme === 'dark'
    ? (locale === 'tr' ? 'Açık editoryal temaya geç' : 'Switch to editorial light theme')
    : (locale === 'tr' ? 'Obsidian koyu temaya geç' : 'Switch to Obsidian dark theme');

  return (
    <button
      type="button"
      className="studio-theme-toggle"
      aria-label={aria}
      title={aria}
      data-testid="theme-toggle"
      onClick={toggle}
    >
      <span aria-hidden="true">{theme === 'dark' ? '☀' : '☾'}</span>
      <span>{label}</span>
    </button>
  );
}
