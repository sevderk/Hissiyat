import {hasLocale} from 'next-intl';
import {setRequestLocale} from 'next-intl/server';
import {notFound} from 'next/navigation';
import {headers} from 'next/headers';
import {Link, redirect} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {researchCopy} from '@/lib/research-copy';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {loadCivilArchive} from '@/lib/civil-archive-server';
import {TrendsWorkbench} from '@/components/trends-workbench';
import {trendsStudyCopy} from '@/lib/trends-study-copy';
import {crossCopy} from '@/lib/cross-study';

export default async function HomePage({params, searchParams}: {
  params: Promise<{locale: string}>; searchParams: Promise<{source?: string | string[]}>;
}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const {source} = await searchParams;
  if (source === 'trends') return redirect({href: '/research?preset=explore#topic-research', locale});
  if (source === 'simulation') return redirect({href: '/lab?preset=community#topic-research', locale});

  const local = isLocalCatalogRequest(await headers());
  const copy = researchCopy[locale];
  const t = copy.home;
  const p = copy.p1;
  const trends = trendsStudyCopy[locale];
  const savedPilot = local && Boolean(await loadCivilArchive());
  const paths = [
    ...(local ? [
      {href: '/research?preset=cross', title: crossCopy[locale].title, body: crossCopy[locale].intro},
      {href: '/research?preset=pageviews', title: copy.sources.pageviews.title, body: copy.sources.pageviews.description},
    ] : []),
    {href: '/research?question=text', title: p.textTitle, body: p.textBody},
    {href: '/research?question=interest', title: t.interestTitle, body: p.interestBody},
    {href: '/catalog?view=cases', title: p.caseTitle, body: p.caseBody},
  ];
  return <main id="main-content" tabIndex={-1} className="product-shell entry-home t1-home">
    <section className="entry-hero" aria-labelledby="product-title">
      <div className="entry-hero-copy">
        <h1 id="product-title">{trends.headline}</h1><p>{trends.intro}</p>
        <div className="entry-hero-actions">
          <Link className="product-primary" href="/research">{t.start}</Link>
          <Link href="/catalog" className="entry-link">{p.browse}</Link>
          {local && <Link href="/results" className="entry-link">{trends.history}</Link>}
        </div>
      </div>
    </section>
    <section className="entry-paths" aria-labelledby="entry-paths-heading" id="topic-research">
      <h2 id="entry-paths-heading">{p.now}</h2>
      <ul>{paths.map(({href, title, body}) => <li key={href}><Link href={href}>
        <div><h3>{title}</h3><p>{body}</p></div>
      </Link></li>)}</ul>
    </section>
    <p className="entry-boundary">{t.boundary}</p>
    <details className="product-disclosure">
      <summary>{locale === 'tr' ? 'Arama ilgisi kaynakları ve erişim durumu' : 'Search-interest sources and access status'}</summary>
      <TrendsWorkbench local={local} />
    </details>
    {savedPilot && <aside className="product-result-card entry-pilot-callout">
      <h2>{p.archiveTitle}</h2><p>{p.archiveBody}</p>
      <Link className="entry-link" href="/research/civil-pilot">{p.archiveAction}</Link>
    </aside>}
    <p className="entry-boundary"><Link className="entry-link" href={local ? '/lab?preset=community' : '/catalog/simulation'}>{p.simulations}</Link> · {p.labBody}</p>
  </main>;
}
