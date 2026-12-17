import type {Metadata} from 'next';
import {Suspense} from 'react';
import {cookies, headers} from 'next/headers';
import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, getTranslations, setRequestLocale} from 'next-intl/server';
import {notFound} from 'next/navigation';
import {LanguageSwitcher} from '@/components/language-switcher';
import {ThemeToggle} from '@/components/theme-toggle';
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
  const nav = researchCopy[locale].nav;
  const local = isLocalCatalogRequest(await headers());
  const cookieStore = await cookies();
  const initialTheme: 'dark' | 'light' = cookieStore.get('hissiyat_theme')?.value === 'light' ? 'light' : 'dark';
  const tr = locale === 'tr';

  return (
    <html lang={locale} data-theme={initialTheme}>
      <body className="min-h-screen antialiased studio-body">
        <NextIntlClientProvider messages={{Dashboard, Navigation, Product}}>
          <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-10 focus:rounded-lg focus:bg-white focus:p-4">
            {t('skipToContent')}
          </a>
          <div className="studio-topbar no-print">
            <header className="product-header">
              <Link href="/" aria-label={t('home')} className="product-brand">
                <span aria-hidden="true" className="product-mark">H</span>
                <span>
                  {t('projectName')}
                  <small>{tr ? 'Kapsamlı İlgi Araştırma Stüdyosu' : 'Comprehensive Attention Research Studio'}</small>
                </span>
              </Link>
              <nav className="product-nav" aria-label={nav.label}>
                <Link href="/research">{nav.research}</Link>
                <Link href="/cases">{nav.cases}</Link>
                <Link href="/pulse">{tr ? 'Gündem Nabzı' : 'Monthly Pulse'}</Link>
                {local && <Link href="/results">{workspaceCopy[locale].nav}</Link>}
                <Link href="/methods">{nav.methods}</Link>
              </nav>
              <div className="studio-topbar-controls">
                <ThemeToggle initialTheme={initialTheme} />
                <Suspense fallback={<span />}><LanguageSwitcher /></Suspense>
              </div>
            </header>
          </div>
          {children}
          <footer className="studio-footer no-print">
            <div className="studio-footer-inner">
              <span className="studio-footer-brand">
                <strong>Hissiyat</strong> · {tr ? 'Yerel, gizlilik öncelikli kamuoyu ve dikkat gözlemevi' : 'Local-first, privacy-preserving public attention observatory'}
              </span>
              <nav className="studio-footer-links" aria-label={tr ? 'İkincil bağlantılar' : 'Secondary links'}>
                <Link href="/research?preset=geo-map">{tr ? 'Küresel Harita' : 'Global Map'}</Link>
                <Link href="/research?preset=text">{tr ? 'Metin Örüntü Labı' : 'Text Pattern Lab'}</Link>
                <Link href="/catalog">{nav.catalog}</Link>
                <Link href="/methods">{tr ? 'Mimari & Güven' : 'Architecture & Trust'}</Link>
              </nav>
            </div>
          </footer>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
