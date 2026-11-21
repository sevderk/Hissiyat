'use client';

import {useLocale} from 'next-intl';
import {Link} from '@/i18n/navigation';
import type {RelatedDraft, RelatedSummary, WorkspaceCopy} from '@/lib/research-workspace';
import {trendsStudyCopy} from '@/lib/trends-study-copy';
import {ResearchResultLayout} from './research-result-layout';

export function TrendsRelatedResult({result, scope, copy}: {result: RelatedSummary; scope: RelatedDraft; copy: WorkspaceCopy}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const study = trendsStudyCopy[locale];
  const fiction = result.source === 'fictional_trends_research';
  const rows = result.matches;
  if ((!fiction && result.source !== 'google_trends_research') || result.method !== 'getTopQueries' ||
      result.measurement !== 'provider_ranked_catalog_matches' || result.scope !== 'term_only' ||
      result.term !== scope.term || !Number.isInteger(result.reviewed_rows) || result.reviewed_rows < 0 ||
      result.reviewed_rows > 100 || !Array.isArray(rows) || rows.length > 3 ||
      rows.some((row, index) => !Object.hasOwn(study.relatedLabels, row.concept) ||
        !Number.isInteger(row.rank) || row.rank < 1 || row.rank > result.reviewed_rows ||
        index > 0 && row.rank <= rows[index - 1].rank) ||
      new Set(rows.map(row => row.concept)).size !== rows.length) {
    return <p role="alert" className="study-error">{copy.errors.invalid_response}</p>;
  }
  const format = new Intl.NumberFormat(locale);
  return <ResearchResultLayout lead={{id: 'related-trends-result', question: study.modes.top_queries,
    answer: rows.length ? study.relatedAnswer.replace('{matched}', format.format(rows.length)) : study.relatedEmpty,
    scope: result.term, badge: fiction ? study.fiction + ' · ' + copy.fixtureLabel : copy.apiLabel}}
    caution={<><p>{study.relatedLimit}</p>{fiction && <p>{copy.fixtureHelp}</p>}</>}
    next={<Link className="entry-link" href="/research?question=interest&mode=rising_queries#trends-workbench">
      {study.modes.rising_queries}
    </Link>}
    details={<>
      <p>{study.methods} · <code>getTopQueries</code></p>
      <p>{study.relatedReviewed.replace('{reviewed}', format.format(result.reviewed_rows))}</p>
      <p>{result.profile}</p>
      {!fiction && <a className="entry-link" href="https://developers.google.com/search/apis/trends">{study.official}</a>}
    </>}>
    {rows.length > 0 && <section className="product-result-card" aria-label={study.relatedMatches}>
      <h3>{study.relatedMatches}</h3>
      <ol className="result-bars">{rows.map(item => <li key={item.concept}>
        <span>{study.relatedLabels[item.concept]}</span>
        <strong>{study.relatedRank.replace('{rank}', format.format(item.rank))}</strong>
      </li>)}</ol>
    </section>}
  </ResearchResultLayout>;
}
