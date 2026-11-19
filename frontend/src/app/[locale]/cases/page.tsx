import {hasLocale} from 'next-intl';
import {getTranslations, setRequestLocale} from 'next-intl/server';
import {notFound} from 'next/navigation';
import {routing} from '@/i18n/routing';
import {CaseCards, SimulationLink} from '@/components/product-cases';

export default async function CasesPage({params}: {params: Promise<{locale: string}>}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const t = await getTranslations('Product');
  return <main id="main-content" tabIndex={-1} className="product-shell">
    <header className="product-page-title"><h1>{t('featured')}</h1><p>{t('caseIntro')}</p></header>
    <CaseCards /><SimulationLink />
  </main>;
}
