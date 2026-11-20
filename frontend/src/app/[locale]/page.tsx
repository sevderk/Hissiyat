import {hasLocale} from 'next-intl';
import {setRequestLocale} from 'next-intl/server';
import {notFound} from 'next/navigation';
import {headers} from 'next/headers';
import {Link, redirect} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {VoteChart} from '@/components/vote-chart';
import {researchCopy} from '@/lib/research-copy';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';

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
  const paths = [
    {href: '/catalog?view=cases', title: t.caseTitle, body: t.caseBody},
    {href: '/research?question=interest', title: t.interestTitle, body: t.interestBody},
    {href: local ? '/lab?preset=community' : '/catalog/simulation', title: local ? t.labTitle : copy.lab.title, body: local ? t.labBody : copy.research.readOnly},
  ];
  return <main id="main-content" tabIndex={-1} className="product-shell entry-home">
    <section className="entry-hero" aria-labelledby="product-title">
      <div className="entry-hero-copy">
        <h1 id="product-title">{t.title}</h1><p>{t.intro}</p>
        <div className="entry-hero-actions">
          <Link className="product-primary" href="/research">{t.start} <span aria-hidden="true">→</span></Link>
          <Link href="/catalog" className="entry-link">{t.browse}</Link>
        </div>
      </div>
      <aside className="entry-preview" aria-labelledby="entry-preview-title">
        <p className="entry-meta">{copy.kind.historical}</p>
        <h2 id="entry-preview-title">{copy.sources.polis.title}</h2>
        <p>{copy.sources.polis.coverage}</p>
        <VoteChart compact />
        <Link className="entry-link" href="/cases/polis">{copy.actions.polis} <span aria-hidden="true">↗</span></Link>
      </aside>
    </section>
    <section className="entry-paths" aria-labelledby="entry-paths-heading" id="topic-research">
      <h2 id="entry-paths-heading">{t.paths}</h2>
      <ul>{paths.map(({href, title, body}) => <li key={href}><Link href={href}>
        <div><h3>{title}</h3><p>{body}</p></div><span aria-hidden="true">↗</span>
      </Link></li>)}</ul>
    </section>
    <p className="entry-boundary">{t.boundary}</p>
  </main>;
}
