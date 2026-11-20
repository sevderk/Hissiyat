import {hasLocale} from 'next-intl';
import {setRequestLocale} from 'next-intl/server';
import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {ResearchRunList} from '@/components/research-workspace-results';
import {loadCivilArchive} from '@/lib/civil-archive-server';
import {routing} from '@/i18n/routing';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {workspaceCopy} from '@/lib/research-workspace';

export default async function ResultsPage({params}: {params: Promise<{locale: string}>}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale) || !isLocalCatalogRequest(await headers())) notFound();
  setRequestLocale(locale);
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
    <ResearchRunList copy={workspaceCopy[locale]} savedPilot={Boolean(await loadCivilArchive())} />
  </main>;
}
