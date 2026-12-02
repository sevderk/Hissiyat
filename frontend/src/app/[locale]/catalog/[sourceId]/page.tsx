import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {hasLocale} from 'next-intl';
import {setRequestLocale} from 'next-intl/server';
import {Link, redirect} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {SourceFacts, TrendsReadiness} from '@/components/research-catalog';
import {isSourceId} from '@/lib/research-catalog';
import {getResearchCatalog} from '@/lib/research-catalog-server';
import {researchCopy} from '@/lib/research-copy';
import {workspaceCopy} from '@/lib/research-workspace';

export default async function SourcePage({params}: {params: Promise<{locale: string; sourceId: string}>}) {
  const {locale, sourceId} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  if (sourceId === 'simulation') return redirect({href: '/research?preset=unified-360', locale});
  if (!isSourceId(sourceId)) notFound();
  const copy = researchCopy[locale];
  const manifest = await getResearchCatalog(await headers());
  const source = manifest.sources.find(source => source.id === sourceId);
  if (!source) notFound();
  const item = copy.sources[sourceId];
  const fallback = sourceId === 'trends' ? manifest.sources.find(entry => entry.id === 'explore')?.next : null;
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page entry-detail">
    <Link className="entry-link entry-back" href="/catalog">← {copy.catalog.back}</Link>
    <header className="entry-title">
      <p className="entry-meta">{copy.kind[source.kind]} · {copy.status[source.status]}</p>
      <h1>{item.title}</h1><p>{item.description}</p>
      <div className="product-actions">
        {source.next && <Link className="entry-action" href={source.next}>{copy.actions[source.id as keyof typeof copy.actions]} →</Link>}
        {fallback && <Link className="entry-action" href={fallback}>{copy.actions.explore} →</Link>}
        {sourceId === 'trends' && manifest.mode === 'local' && <Link className="entry-link" href="/research?preset=trends">{workspaceCopy[locale].configure} →</Link>}
        <Link className="entry-link" href={{pathname: '/research', query: {question: source.question}, hash: '#compatible-sources'}}>{copy.catalog.related}</Link>
      </div>
    </header>
    {sourceId === 'trends' && <TrendsReadiness status={manifest.trends} copy={copy.trends} />}
    <SourceFacts id={sourceId} copy={copy} />
    <details className="product-disclosure">
      <summary>{copy.catalog.version}</summary><p><code>{source.revision}</code></p>
    </details>
  </main>;
}
