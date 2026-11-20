import type {Metadata} from 'next';
import {Suspense} from 'react';
import {headers} from 'next/headers';
import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, getTranslations, setRequestLocale} from 'next-intl/server';
import {notFound} from 'next/navigation';
import {LanguageSwitcher} from '@/components/language-switcher';
import {Link} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {researchCopy} from '@/lib/research-copy';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {workspaceCopy} from '@/lib/research-workspace';
import '../globals.css';

type Props = {
  children: React.ReactNode;
  params: Promise<{locale: string}>;
};

export function generateStaticParams() {
  return routing.locales.map((locale) => ({locale}));
}

export async function generateMetadata({params}: Omit<Props, 'children'>): Promise<Metadata> {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  const t = await getTranslations({locale, namespace: 'Metadata'});
  return {title: t('title'), description: t('description')};
}

export default async function LocaleLayout({children, params}: Props) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const t = await getTranslations('Navigation');
  const {Dashboard, Navigation, Product} = await getMessages();
  const product = await getTranslations('Product');
  const nav = researchCopy[locale].nav;
  const local = isLocalCatalogRequest(await headers());

  return (
    <html lang={locale}>
      <body className="min-h-screen antialiased">
        <NextIntlClientProvider messages={{Dashboard, Navigation, Product}}>
          <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-10 focus:rounded-lg focus:bg-white focus:p-4">
            {t('skipToContent')}
          </a>
          <header className="product-header">
            <Link href="/" aria-label={t('home')} className="product-brand"><span aria-hidden="true" className="product-mark">H</span>
              <span>{t('projectName')}<small>{product('brandDetail')}</small></span></Link>
            <nav className="product-nav" aria-label={nav.label}>
              <Link href="/research">{nav.research}</Link><Link href="/catalog">{nav.catalog}</Link>
              {local && <Link href="/results">{workspaceCopy[locale].nav}</Link>}
              <Link href="/methods">{nav.methods}</Link>
            </nav>
            <Suspense fallback={<span />}><LanguageSwitcher /></Suspense>
          </header>
          {children}
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
