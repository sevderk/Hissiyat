import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, setRequestLocale} from 'next-intl/server';
import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {ResearchWorkspaceForm} from '@/components/research-workspace-form';
import {routing} from '@/i18n/routing';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {workspaceCopy} from '@/lib/research-workspace';

export default async function DraftPage({params}: {params: Promise<{locale: string; draftId: string}>}) {
  const {locale, draftId} = await params;
  if (!hasLocale(routing.locales, locale) || !/^[a-f0-9]{32}$/.test(draftId) || !isLocalCatalogRequest(await headers())) notFound();
  setRequestLocale(locale);
  const {TopicResearch} = await getMessages();
  const copy = workspaceCopy[locale];
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
    <NextIntlClientProvider messages={{TopicResearch}}>
      <ResearchWorkspaceForm key={draftId} draftId={draftId} copy={copy} />
    </NextIntlClientProvider>
  </main>;
}
