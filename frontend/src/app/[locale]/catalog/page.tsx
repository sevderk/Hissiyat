import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {hasLocale} from 'next-intl';
import {setRequestLocale} from 'next-intl/server';
import {Link} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {SourceCards} from '@/components/research-catalog';
import {getResearchCatalog} from '@/lib/research-catalog-server';
import {researchCopy} from '@/lib/research-copy';

export default async function CatalogPage({params, searchParams}: {
  params: Promise<{locale: string}>; searchParams: Promise<{view?: string | string[]}>;
}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const casesOnly = (await searchParams).view === 'cases';
  const copy = researchCopy[locale];
  const manifest = await getResearchCatalog(await headers());
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
    <header className="entry-title"><h1>{copy.catalog[casesOnly ? 'casesTitle' : 'title']}</h1>
      <p>{copy.catalog[casesOnly ? 'casesIntro' : 'intro']}</p></header>
    <nav className="entry-filters" aria-label={copy.catalog.title}>
      <Link href="/catalog" aria-current={!casesOnly ? 'page' : undefined}>{copy.catalog.everything}</Link>
      <Link href="/catalog?view=cases" aria-current={casesOnly ? 'page' : undefined}>{copy.catalog.casesTitle}</Link>
    </nav>
    <SourceCards copy={copy} sources={manifest.sources.filter(source => casesOnly ? source.tier === 'available' : source.tier !== 'candidate')} />
    {!casesOnly && <details className="product-disclosure">
      <summary>{copy.catalog.candidates}</summary><SourceCards copy={copy} sources={manifest.sources.filter(source => source.tier === 'candidate')} />
    </details>}
  </main>;
}
