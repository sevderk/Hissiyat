'use client';

import {useLocale, useTranslations} from 'next-intl';
import {useSyncExternalStore} from 'react';
import {useSearchParams} from 'next/navigation';
import {Link, usePathname} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {navigationContext} from '@/lib/research-catalog';

function listenToHash(update: () => void) {
  window.addEventListener('hashchange', update);
  window.addEventListener('popstate', update);
  return () => {
    window.removeEventListener('hashchange', update);
    window.removeEventListener('popstate', update);
  };
}

export function LanguageSwitcher() {
  const locale = useLocale();
  const pathname = usePathname();
  const query = useSearchParams();
  const hash = useSyncExternalStore(listenToHash, () => window.location.hash, () => '');
  const target = navigationContext(pathname, query, hash);
  const t = useTranslations('Navigation');

  return (
    <nav aria-label={t('languageLabel')} className="studio-lang-switch">
      {routing.locales.map((targetLocale) => (
        <Link
          key={targetLocale}
          href={target}
          locale={targetLocale}
          lang={targetLocale}
          aria-current={locale === targetLocale ? 'page' : undefined}
          className={`studio-lang-item ${locale === targetLocale ? 'is-active' : ''}`}
        >
          {t(targetLocale === 'tr' ? 'turkish' : 'english')}
        </Link>
      ))}
    </nav>
  );
}
