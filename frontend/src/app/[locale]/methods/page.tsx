import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {routing} from '@/i18n/routing';
import {notFound} from 'next/navigation';
import {getMessages, getTranslations, setRequestLocale} from 'next-intl/server';
import {AnalysisDashboard} from '@/components/analysis-dashboard';
import {CivilComparison} from '@/components/civil-comparison';
import {LocalAnalysis} from '@/components/local-analysis';
import {ResearchFindings} from '@/components/research-findings';
import {TrendsResearchPreview} from '@/components/trends-research-preview';
import {isLocalAnalysisEnabled} from '@/lib/local-analysis-contract';
import {isResearchPreviewEnabled} from '@/lib/research-preview';
import {isResearchEnabled} from '@/lib/topic-research';
import {isTrendsPreviewEnabled} from '@/lib/trends-research';

export default async function MethodsPage({params}: {params: Promise<{locale: string}>}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const t = await getTranslations('Product');
  const dashboard = await getTranslations('Dashboard');
  const {TopicResearch, LocalAnalysis: analysis, TrendsResearch, Product, ResultPresentation} = await getMessages();
  const local = isResearchEnabled(process.env.NODE_ENV, process.env.HISSIYAT_LOCAL_RESEARCH);
  const showResearch = isResearchPreviewEnabled(process.env.NODE_ENV, process.env.HISSIYAT_RESEARCH_PREVIEW);
  const showAnalysis = isLocalAnalysisEnabled(process.env.NODE_ENV, process.env.HISSIYAT_LOCAL_TEXT_ANALYSIS);
  const showTrends = isTrendsPreviewEnabled(process.env.NODE_ENV, process.env.HISSIYAT_TRENDS_PREVIEW);
  return <main id="main-content" tabIndex={-1} className="product-shell">
    <header className="product-page-title"><h1>{t('methods')}</h1><p>{t('methodsIntro')}</p></header>
    <NextIntlClientProvider messages={{TopicResearch, LocalAnalysis: analysis, TrendsResearch, Product, ResultPresentation}}>
      <details id="historical-methods" className="product-method"><summary>{t('methodsCase')}</summary><CivilComparison interactive={local} /></details>
      {showResearch && <details className="product-method"><summary>{t('methodsModels')}</summary><ResearchFindings /></details>}
      {showAnalysis && <details className="product-method"><summary>{t('methodsLab')}</summary><LocalAnalysis /></details>}
      {showTrends && <details className="product-method"><summary>{t('methodsTrend')}</summary><TrendsResearchPreview /></details>}
      {local && <details className="product-method"><summary>{t('methodsSynthetic')}</summary>
        <section id="synthetic-demo" className="analysis-section" aria-labelledby="synthetic-heading">
          <h2 id="synthetic-heading">{dashboard('noticeTitle')}</h2><p className="section-description">{dashboard('notice')}</p><AnalysisDashboard />
        </section>
      </details>}
    </NextIntlClientProvider>
  </main>;
}
