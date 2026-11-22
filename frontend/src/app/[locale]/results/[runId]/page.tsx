import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, setRequestLocale} from 'next-intl/server';
import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {ResearchRunPage} from '@/components/research-workspace-results';
import {routing} from '@/i18n/routing';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {workspaceCopy} from '@/lib/research-workspace';

export default async function ResultPage({params}: {params: Promise<{locale: string; runId: string}>}) {
  const {locale, runId} = await params;
  if (!hasLocale(routing.locales, locale) || !/^[a-f0-9]{32}$/.test(runId) || !isLocalCatalogRequest(await headers())) notFound();
  setRequestLocale(locale);
  const {TopicResearch, Product, ResultPresentation} = await getMessages();
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page research-result-page">
    <NextIntlClientProvider messages={{TopicResearch, Product, ResultPresentation}}>
      <ResearchRunPage key={runId} runId={runId} copy={workspaceCopy[locale]} />
    </NextIntlClientProvider>
  </main>;
}
