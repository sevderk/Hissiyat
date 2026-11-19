import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {routing} from '@/i18n/routing';
import {notFound} from 'next/navigation';
import {getMessages, getTranslations, setRequestLocale} from 'next-intl/server';
import {TopicResearch} from '@/components/topic-research';
import {CaseCards, SimulationLink} from '@/components/product-cases';
import {VoteChart} from '@/components/vote-chart';
import {Link} from '@/i18n/navigation';
import {isResearchEnabled} from '@/lib/topic-research';

export default async function HomePage({params, searchParams}: {
  params: Promise<{locale: string}>; searchParams: Promise<{source?: string | string[]}>;
}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const {source} = await searchParams;
  const preset = source === 'trends' || source === 'simulation' ? source : undefined;
  const t = await getTranslations('Product');
  const {TopicResearch: topic, Product, ResultPresentation} = await getMessages();
  const enabled = isResearchEnabled(process.env.NODE_ENV, process.env.HISSIYAT_LOCAL_RESEARCH);
  return <main id="main-content" tabIndex={-1} className="product-shell">
    {!preset && <>
      <section className="product-hero" aria-labelledby="product-title">
        <div className="product-hero-copy"><h1 id="product-title">{t('heroTitle')}</h1><p>{t('heroBody')}</p>
          <div className="product-actions"><a className="product-primary" href="#topic-research">{t('start')} <span aria-hidden="true">→</span></a>
            <Link className="product-hero-link" href="/cases">{t('openCases')}</Link></div>
        </div>
        <div className="product-hero-card"><span className="product-tag">{t('verified')}</span><h2>{t('polisTitle')}</h2>
          <p>{t('polisSubtitle')}</p><VoteChart compact />
          <Link className="product-text-link" href="/cases/polis">{t('openCase')} <span aria-hidden="true">↗</span></Link>
        </div>
      </section>
      <section className="product-section" aria-labelledby="featured-heading"><div className="product-section-head">
        <div><h2 id="featured-heading">{t('featured')}</h2><p>{t('featuredIntro')}</p></div>
        <Link className="product-text-link" href="/cases">{t('openCases')} →</Link></div><CaseCards /></section>
    </>}
    <NextIntlClientProvider messages={{TopicResearch: topic, Product, ResultPresentation}}>
      <TopicResearch key={preset ?? 'default'} enabled={enabled} preset={preset} />
    </NextIntlClientProvider>
    {!preset && <SimulationLink />}
  </main>;
}
