import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, setRequestLocale} from 'next-intl/server';
import {Link} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {ResearchWorkspaceForm} from '@/components/research-workspace-form';
import {LocalAnalysis} from '@/components/local-analysis';
import {isLocalAnalysisEnabled} from '@/lib/local-analysis-contract';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {researchCopy} from '@/lib/research-copy';
import {workspaceCopy} from '@/lib/research-workspace';

export default async function LabPage({params}: {params: Promise<{locale: string}>}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const copy = researchCopy[locale];
  const local = isLocalCatalogRequest(await headers());
  const {TopicResearch, Product, LocalAnalysis: analysis} = await getMessages();
  const showAnalysis = isLocalAnalysisEnabled(process.env.NODE_ENV, process.env.HISSIYAT_LOCAL_TEXT_ANALYSIS);
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
    {local ? <NextIntlClientProvider messages={{TopicResearch, Product, LocalAnalysis: analysis}}>
      <ResearchWorkspaceForm source="simulation" copy={workspaceCopy[locale]} />
      {showAnalysis && <details className="product-method" id="local-text-analysis"><summary>{analysis.title}</summary><LocalAnalysis /></details>}
    </NextIntlClientProvider> : <header className="entry-title"><h1>{copy.lab.title}</h1><p>{copy.research.readOnly}</p></header>}
    <Link href="/methods" className="entry-link">{copy.lab.methods} →</Link>
  </main>;
}
