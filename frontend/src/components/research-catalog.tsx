import {Link} from '@/i18n/navigation';
import type {ResearchCatalog, SourceId} from '@/lib/research-catalog';
import type {ResearchCopy} from '@/lib/research-copy';

export function SourceCards({sources, copy}: {sources: ResearchCatalog['sources']; copy: ResearchCopy}) {
  return <ul className="entry-source-list">
    {sources.map(source => {
      const item = copy.sources[source.id];
      return <li key={source.id} className="entry-source" data-source={source.id}>
        <div className="entry-source-copy">
          <p className="entry-meta">{copy.kind[source.kind]} <span aria-hidden="true">·</span> {copy.status[source.status]}</p>
          <h3><Link href={`/catalog/${source.id}`}>{item.title}</Link></h3>
          <p>{item.description}</p>
        </div>
        {source.next && <Link className="entry-action" href={source.next}>{copy.actions[source.id as keyof ResearchCopy['actions']]} <span aria-hidden="true">→</span></Link>}
      </li>;
    })}
  </ul>;
}

export function TrendsReadiness({status, copy}: {status: ResearchCatalog['trends']; copy: ResearchCopy['trends']}) {
  const context = {unknown: copy.unknown, read_only: copy.readOnly};
  const rows = [
    [copy.account, copy.verified],
    [copy.credential, status.credential === 'configured' ? copy.configured : status.credential === 'missing' ? copy.missingKey : context[status.credential]],
    [copy.authorization, status.authorization === 'armed' ? copy.armed : status.authorization === 'missing' ? copy.missingApproval : context[status.authorization]],
    [copy.semantics, copy.semanticsPending],
    [copy.display, copy.displayPending],
    [copy.execution, status.execution === 'read_only' ? copy.readOnly : copy.b2],
  ];
  return <section className="entry-readiness" aria-labelledby="trends-readiness">
    <h2 id="trends-readiness">{copy.title}</h2>
    <dl>{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
  </section>;
}

export function SourceFacts({id, copy}: {id: SourceId; copy: ResearchCopy}) {
  const item = copy.sources[id];
  return <dl className="entry-facts">
    {(['measure', 'coverage', 'inputs', 'access', 'limits'] as const).map(field =>
      <div key={field}><dt>{copy.catalog[field]}</dt><dd>{item[field]}</dd></div>)}
  </dl>;
}
