import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {routing} from '@/i18n/routing';
import {getMessages, getTranslations, setRequestLocale} from 'next-intl/server';
import {notFound} from 'next/navigation';
import {CommentsCase, PolisCase} from '@/components/product-cases';
import {Link} from '@/i18n/navigation';
import {isResearchEnabled} from '@/lib/topic-research';

export default async function CasePage({params}: {params: Promise<{locale: string; caseId: string}>}) {
  const {locale, caseId} = await params;
  if (caseId !== 'polis' && caseId !== 'comments') notFound();
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const t = await getTranslations('Product');
  const r = await getTranslations('ResultPresentation');
  const {TopicResearch, Product, ResultPresentation} = await getMessages();
  const interactive = isResearchEnabled(process.env.NODE_ENV, process.env.HISSIYAT_LOCAL_RESEARCH);
  return <main id="main-content" tabIndex={-1} className="product-shell product-case-page">
    <nav className="product-source-links" aria-label={t('cases')}>
      <Link href="/cases" className="product-text-link">← {t('cases')}</Link>
      <Link href="/#topic-research" className="product-text-link">{r('back')}</Link>
    </nav>
    <header className="product-page-title"><span className="product-tag">{t('historical')}</span>
      <h1>{t(`${caseId}Title`)}</h1><p>{t(`${caseId}Subtitle`)}</p></header>
    <NextIntlClientProvider messages={{TopicResearch, Product, ResultPresentation}}>
      {caseId === 'polis' ? <PolisCase interactive={interactive} /> : <CommentsCase interactive={interactive} />}
    </NextIntlClientProvider>
    {!interactive && <p className="product-note">{t('localDisabled')}</p>}
  </main>;
}
