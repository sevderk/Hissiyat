import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, setRequestLocale} from 'next-intl/server';
import {TextStudyResult} from '@/components/text-study';
import {Link} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {civilArchiveResult, loadCivilArchive} from '@/lib/civil-archive-server';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {researchCopy} from '@/lib/research-copy';

export default async function CivilPilotPage({params, searchParams}: {
  params: Promise<{locale: string}>; searchParams: Promise<{study?: string | string[]}>;
}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale) || !isLocalCatalogRequest(await headers())) notFound();
  setRequestLocale(locale);
  const archive = await loadCivilArchive();
  const copy = researchCopy[locale].p1;
  const study = (await searchParams).study === 'topics' ? 'topics' : 'terms';
  const result = archive && civilArchiveResult(archive, study);
  const {ResultPresentation} = await getMessages();
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
    <Link className="entry-link entry-back" href="/research?question=text">{copy.archiveBack}</Link>
    <header className="entry-title result-page-title"><h1>{copy.archiveResultTitle}</h1>
      {result && <p>{copy.archiveScope} · {copy.archivePageHelp}</p>}
    </header>
    {result ? <>
      <nav className="entry-filters" aria-label={copy.archiveTitle}>
        <Link href="/research/civil-pilot" aria-current={study === 'terms' ? 'page' : undefined}>{copy.archiveTerms}</Link>
        <Link href="/research/civil-pilot?study=topics" aria-current={study === 'topics' ? 'page' : undefined}>{copy.archiveTopics}</Link>
      </nav>
      <NextIntlClientProvider messages={{ResultPresentation}}>
        <TextStudyResult key={study} scope={result.scope} result={result}
          archiveCaution={study === 'topics' ? copy.archiveChange : copy.archiveYears}
          archiveNote={study === 'terms' ? copy.archiveRepeated : undefined} />
      </NextIntlClientProvider>
    </> : <>
      <p className="entry-note" role="status">{copy.archiveUnavailable}</p>
      <Link className="entry-link" href="/cases/comments">{researchCopy[locale].actions.civil}</Link>
    </>}
  </main>;
}
