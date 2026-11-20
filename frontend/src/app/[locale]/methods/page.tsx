import {headers} from 'next/headers';
import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {routing} from '@/i18n/routing';
import {notFound} from 'next/navigation';
import {getMessages, getTranslations, setRequestLocale} from 'next-intl/server';
import {AnalysisDashboard} from '@/components/analysis-dashboard';
import {CivilComparison} from '@/components/civil-comparison';
import {ResearchFindings} from '@/components/research-findings';
import {isLocalAnalysisEnabled} from '@/lib/local-analysis-contract';
import {isResearchPreviewEnabled} from '@/lib/research-preview';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {Link} from '@/i18n/navigation';

export default async function MethodsPage({params}: {params: Promise<{locale: string}>}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const t = await getTranslations('Product');
  const dashboard = await getTranslations('Dashboard');
  const {Dashboard, TopicResearch} = await getMessages();
  const local = isLocalCatalogRequest(await headers());
  const showResearch = local && isResearchPreviewEnabled(process.env.NODE_ENV, process.env.HISSIYAT_RESEARCH_PREVIEW);
  const showAnalysis = local && isLocalAnalysisEnabled(process.env.NODE_ENV, process.env.HISSIYAT_LOCAL_TEXT_ANALYSIS);
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page methods-page">
    <header className="product-page-title"><h1>{t('methods')}</h1><p>{t('methodsIntro')}</p></header>
    <NextIntlClientProvider messages={{Dashboard, TopicResearch}}>
      <details id="historical-methods" className="product-method"><summary>{t('methodsCase')}</summary><CivilComparison /></details>
      {showResearch && <details className="product-method"><summary>{t('methodsModels')}</summary><ResearchFindings /></details>}
      {showAnalysis && <p className="product-actions"><Link className="entry-link" href="/lab#local-text-analysis">{t('methodsLab')} →</Link></p>}
      {local && <details className="product-method"><summary>{t('methodsSynthetic')}</summary>
        <section id="synthetic-demo" className="analysis-section" aria-labelledby="synthetic-heading">
          <h2 id="synthetic-heading">{dashboard('noticeTitle')}</h2><p className="section-description">{dashboard('notice')}</p><AnalysisDashboard />
        </section>
      </details>}
    </NextIntlClientProvider>
  </main>;
}
