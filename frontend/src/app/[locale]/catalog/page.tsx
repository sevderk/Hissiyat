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
  const cases = manifest.sources.filter(source => source.tier === 'available');
  const live = manifest.sources.filter(source => source.tier === 'live');
  const files = manifest.sources.filter(source => source.tier === 'file');
  const optional = manifest.sources.filter(source => source.tier === 'pending' || source.tier === 'simulation');
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
    <header className="entry-title"><h1>{copy.catalog[casesOnly ? 'casesTitle' : 'title']}</h1>
      <p>{copy.catalog[casesOnly ? 'casesIntro' : 'intro']}</p></header>
    <nav className="entry-filters" aria-label={copy.catalog.title}>
      <Link href="/catalog" aria-current={!casesOnly ? 'page' : undefined}>{copy.catalog.everything}</Link>
      <Link href="/catalog?view=cases" aria-current={casesOnly ? 'page' : undefined}>{copy.catalog.casesTitle}</Link>
    </nav>
    {casesOnly ? <SourceCards copy={copy} sources={cases} /> : <>
      <div className="entry-section-head"><h2>{copy.kind.official}</h2></div>
      <SourceCards copy={copy} sources={live} />
      <div className="entry-section-head"><h2>{copy.kind.user_file}</h2></div>
      <SourceCards copy={copy} sources={files} />
      <div className="entry-section-head"><h2>{copy.catalog.casesTitle}</h2></div>
      <SourceCards copy={copy} sources={cases} />
      <details className="product-disclosure">
        <summary>{copy.p1.optionalSources}</summary>
        <SourceCards copy={copy} sources={optional} />
      </details>
    </>}
    {!casesOnly && <details className="product-disclosure">
      <summary>{copy.catalog.candidates}</summary><SourceCards copy={copy} sources={manifest.sources.filter(source => source.tier === 'candidate')} />
    </details>}
  </main>;
}
