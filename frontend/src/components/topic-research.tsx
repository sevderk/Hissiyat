'use client';

import {useLocale, useTranslations} from 'next-intl';
import {type ReactNode, useState} from 'react';
import {DiscussionEvidence} from './discussion-evidence';
import {ResearchResultLayout} from './research-result-layout';
import {Link} from '@/i18n/navigation';
import {expressionCategories} from '@/lib/local-analysis-contract';
import {civilDistribution, civilScreeningReasons, topicEvidence, type ResearchResult} from '@/lib/topic-research';
import styles from './topic-research.module.css';

function methodTitle(method: string) {
  return method === 'nmf' ? 'TF-IDF + NMF' : 'MiniLM + K-means';
}

export function DiscussionResearchResult({result, interpretation}: {result: ResearchResult; interpretation?: ReactNode}) {
  const r = useTranslations('ResultPresentation');
  const p = useTranslations('Product');
  if (result.records.length) return <ResearchResults result={result} interpretation={interpretation} />;
  return <div data-testid="research-no-matches">
    <ResearchResultLayout lead={{id: 'topic-results-heading', question: r('discussionQuestion', {query: result.scope.query}),
      answer: r('noMatchesQuery', {query: result.scope.query}), badge: p('simulation')}}>
      <p>{r('emptyFixture')}</p>
      <Link className="entry-link" href="/lab?preset=community">{r('loadSimulation')}</Link>
    </ResearchResultLayout>
  </div>;
}
function ResearchResults({result, interpretation}: {result: ResearchResult; interpretation?: ReactNode}) {
  const t = useTranslations('TopicResearch');
  const product = useTranslations('Product');
  const presentation = useTranslations('ResultPresentation');
  const locale = useLocale();
  const [selectedPeriod, setSelectedPeriod] = useState<string>();
  const {scope, records, discussion_analysis: analysis, dataset_document: dataset} = result;
  const number = new Intl.NumberFormat(locale);
  const day = new Intl.DateTimeFormat(locale, {timeZone: 'UTC', dateStyle: 'medium'});
  const dateTime = new Intl.DateTimeFormat(locale, {timeZone: 'UTC', dateStyle: 'medium', timeStyle: 'short'});
  const month = new Intl.DateTimeFormat(locale, {timeZone: 'UTC', month: 'short', year: 'numeric'});
  const timeline = new Map<string, {post: number; comment: number}>();
  for (const record of records) {
    const key = record.published_at.slice(0, dataset ? 7 : 10);
    const counts = timeline.get(key) ?? {post: 0, comment: 0};
    counts[record.kind] += 1;
    timeline.set(key, counts);
  }
  if (scope.source === 'lemmy_fixture') {
    for (let millis = Date.parse(scope.start_date); millis <= Date.parse(scope.end_date); millis += 86400000) {
      const key = new Date(millis).toISOString().slice(0, 10);
      if (!timeline.has(key)) timeline.set(key, {post: 0, comment: 0});
    }
  }
  const largestPeriod = Math.max(1, ...[...timeline.values()].map(count => count.post + count.comment));
  const periods = [...timeline].sort(([left], [right]) => left.localeCompare(right));
  const activePeriod = selectedPeriod && timeline.has(selectedPeriod) ? selectedPeriod : periods[0][0];
  const commentCount = records.filter(record => record.kind === 'comment').length;
  const analyzedCount = analysis?.evidence_rows.length ?? 0;
  const analysisComments = analysis?.evidence_rows.filter(index => records[index].kind === 'comment').length ?? 0;
  const signals = analysis?.expression_signals;
  const signalCounts = signals ? {...signals.emotions, ...signals.needs, ...signals.experiences} : null;
  const simulated = scope.source === 'lemmy_fixture' || scope.source === 'fictional';
  const community = scope.source === 'lemmy_fixture' && scope.query === 'community services';
  const matches = signalCounts ? Object.values(expressionCategories).flat()
    .filter(signal => signalCounts[signal] > 0)
    .sort((left, right) => signalCounts[right] - signalCounts[left]) : [];
  const publicDays = records.map(record => record.published_at).sort();
  const formatDay = (value: string) => day.format(new Date(value));
  const phrases = scope.query.split('|').map(part => part.trim());
  const archiveRecords = records.filter(record => record.source === 'civil_comments');
  const distinct = (field: 'article_id' | 'publication_id') =>
    new Set(archiveRecords.map(record => record[field]).filter(value => value !== null)).size;
  return (
    <ResearchResultLayout className={styles.results} interpretation={interpretation} lead={{id: 'topic-results-heading',
      question: community ? presentation('simulationQuestion') : presentation('discussionQuestion', {query: scope.query}),
      scope: `${t(scope.source)} · ${formatDay(publicDays[0])} – ${formatDay(publicDays[publicDays.length - 1])} UTC`,
      badge: simulated ? product('simulation') : undefined,
      answer: presentation('discussionAnswer', {total: records.length, posts: records.length - commentCount,
        comments: commentCount, first: formatDay(publicDays[0]), last: formatDay(publicDays[publicDays.length - 1])})}}
      caution={simulated && <p>{presentation('fixtureScope')}</p>}>
      <div className={styles.grid}>
        <section className={styles.panel} aria-labelledby="topic-timeline-heading">
          <h3 id="topic-timeline-heading">{t('timeline')}</h3>
          <p className={styles.hint}>{scope.source === 'lemmy_fixture' ? presentation('activityScope') : t(dataset ? 'civilTimeline' : 'timelineHelp')}</p>
          <div className="activity-chart" aria-label={product('timelineLabel')}>
            {periods.map(([date, count]) => <button key={date} type="button" aria-pressed={date === activePeriod}
              aria-label={product('timelineValue', {date: dataset ? month.format(new Date(`${date}-01`)) : formatDay(date), posts: count.post, comments: count.comment})}
              onClick={() => setSelectedPeriod(date)}>
              {count.comment > 0 && <span aria-hidden="true" className="activity-comments" style={{height: `${100 * count.comment / largestPeriod}%`}} />}
              {count.post > 0 && <span aria-hidden="true" className="activity-posts" style={{height: `${100 * count.post / largestPeriod}%`}} />}
            </button>)}
          </div>
          <ul className="result-legend" aria-label={presentation('activityLegend')}>
            <li><i className="activity-posts" aria-hidden="true" />{t('posts')}</li>
            <li><i className="activity-comments" aria-hidden="true" />{t('comments')}</li>
          </ul>
          {activePeriod && <p className="activity-chart-note" aria-live="polite">{product('timelineValue', {
            date: dataset ? month.format(new Date(`${activePeriod}-01`)) : formatDay(activePeriod),
            posts: timeline.get(activePeriod)!.post, comments: timeline.get(activePeriod)!.comment})}</p>}
        </section>
        {analyzedCount > 0 && signalCounts && <section className={styles.panel} aria-labelledby="discussion-signals-heading">
          <h3 id="discussion-signals-heading">{presentation('visiblePatterns')}</h3>
          {matches.length > 0 ? <>
            <p>{presentation('leadSignal', {denominator: analyzedCount, count: signalCounts[matches[0]], label: t(`signals.${matches[0]}`)})}</p>
            <dl className={styles.signalCounts}>{matches.slice(0, 5).map(signal => <div key={signal}>
              <dt>{t(`signals.${signal}`)}<div className="signal-meter" aria-hidden="true"><span style={{width: `${100 * signalCounts[signal] / analyzedCount}%`}} /></div></dt>
              <dd>{number.format(signalCounts[signal])}/{number.format(analyzedCount)}</dd>
            </div>)}</dl>
          </> : <p>{presentation('emptySignals')}</p>}
          <p className={styles.hint}>{t('expressionMethod')}</p>
        </section>}
      </div>
      <details className="product-disclosure result-details"><summary>{presentation('details')}</summary>
        <dl className={styles.metrics} data-testid="research-counts">
          {dataset && <div><dt>{t('civilExamined')}</dt><dd>{number.format(dataset.examined)}</dd></div>}
          <div><dt>{t(dataset ? 'civilMatched' : scope.source === 'wikimedia' ? 'screened' : 'retrieved')}</dt><dd>{number.format(result.retrieved)}</dd></div>
          <div><dt>{t('accepted')}</dt><dd>{number.format(dataset?.eligible ?? records.length)}</dd></div>
          {result.discussion_document && <div><dt>{t('analyzedDocuments')}</dt><dd>{number.format(analyzedCount)}</dd></div>}
          {dataset ? <div><dt>{t('civilSelected')}</dt><dd>{number.format(commentCount)}</dd></div> : <>
            <div><dt>{t('posts')}</dt><dd>{number.format(records.length - commentCount)}</dd></div>
            <div><dt>{t('comments')}</dt><dd>{number.format(commentCount)}</dd></div>
          </>}
          <div><dt>{t('unknownGeography')}</dt><dd>{number.format(records.length)}</dd></div>
        </dl>
        <details className={`product-disclosure ${styles.coverage}`}>
          <summary>{t('coverage')}</summary>
          {result.discussion_document && <>
            <p>{t('discussionRetrieved', {time: dateTime.format(new Date(result.discussion_document.retrieved_at))})}</p>
            <p>{t('discussionCountBasis')}</p>
          </>}
          <p>{t(dataset ? 'civilCoverage' : scope.source === 'wikimedia' ? 'wikiCoverage' : scope.source === 'fictional' ? 'fictionalCoverage' : scope.source === 'lemmy_fixture' ? 'lemmyFixtureHelp' : scope.source === 'lemmy'
            ? scope.content === 'comments' ? 'lemmyCommentsCoverage' : 'lemmyCoverage' : 'blueskyCoverage')}</p>
          {dataset && <>
            <p>{t(phrases.length === 1 ? 'civilLiteral' : 'civilAnyPhrase', {phrases: phrases.join(' · ')})}</p>
            <p>{t('civilDistinct', {articles: distinct('article_id'), publications: distinct('publication_id'), count: records.length})}</p>
          </>}
          {scope.source !== 'fictional' && <p>{t(dataset ? 'civilSafety' : scope.source === 'wikimedia' ? 'wikiSafety' : scope.source === 'lemmy' || scope.source === 'lemmy_fixture' ? 'lemmySafety' : 'blueskySafety')}</p>}
          {result.retrieved !== (dataset?.eligible ?? records.length) && <p>{t(dataset ? 'civilExcluded' : 'excluded',
            {dates: result.outside_dates, invalid: result.invalid_records, duplicates: result.duplicates, restricted: result.excluded_records})}</p>}
          {dataset && result.excluded_records > 0 && <p>{t('civilScreening', Object.fromEntries(
            civilScreeningReasons.map(reason => [reason, number.format(dataset.screening[reason])])
          ))}</p>}
          {records.length > 0 && <p>{t('observedDates', {first: formatDay(records[0].published_at), last: formatDay(records[records.length - 1].published_at)})}</p>}
          <p>{t(dataset ? records.length === 0 ? 'civilEmpty' : 'civilLimitations' : records.length === 0 ? 'empty' : 'limitations')}</p>
        </details>
        <section className={styles.panel} aria-labelledby="discussion-topics-heading">
          <h3 id="discussion-topics-heading">{t('topicExploration')}</h3>
          {!analysis ? <p className={styles.hint}>{t(scope.source === 'fictional' ? 'analysisOptional' : 'analysisWithheld')}</p> : <>
            <p className={styles.hint}>{t('analysisBasis', {total: analyzedCount,
              posts: analyzedCount - analysisComments, comments: analysisComments})}</p>
            <p className={styles.hint}>{t(`topicStatuses.${analysis.topics_status}`)}</p>
            {analysis.topics && <div className={styles.methodGroups}>
              {Object.entries(analysis.topics.methods).map(([method, grouping]) => <div key={method}>
                <h4>{methodTitle(method)}</h4>
                <ol>
                  {grouping.groups.map((group, index) => <li key={index}>
                    {t('topicGroupCount', {index: index + 1, count: group.size})}
                    {group.keywords.length > 0 && <p className={styles.hint}>{group.keywords.join(', ')}</p>}
                  </li>)}
                </ol>
                {grouping.unassigned > 0 && <p className={styles.hint}>{t('unassigned', {count: grouping.unassigned})}</p>}
                {grouping.iteration_limit && <p className={styles.hint}>{t('iterationLimit')}</p>}
              </div>)}
            </div>}
          </>}
        </section>
        {analyzedCount > 0 && signalCounts && <section className={styles.panel}>
          <h3>{presentation('allPatterns')}</h3>
          <dl className={styles.signalCounts}>{Object.values(expressionCategories).flat().map(signal =>
            <div key={signal}><dt>{t(`signals.${signal}`)}</dt><dd>{number.format(signalCounts[signal])}/{number.format(analyzedCount)}</dd></div>)}</dl>
        </section>}
        <details className={`${styles.panel} product-disclosure`} aria-labelledby="topic-explorer-heading">
          <summary id="topic-explorer-heading">{t('explorer')}</summary>
          {scope.source !== 'fictional' && <p className={styles.hint}>{t(dataset ? 'civilContext' : 'linkOnly')}</p>}
          <ol className={styles.explorer}>
            {records.map((record, index) => <li id={`research-document-${index}`} key={`${record.reference ?? record.published_at}-${index}`}>
              <p><time dateTime={record.published_at}>{dateTime.format(new Date(record.published_at))} UTC</time>
                <span> · {t(record.kind === 'post' ? 'post' : 'comment')} · {record.source === 'lemmy' && record.source_language_id !== null
                  ? t('lemmyLanguageId', {id: record.source_language_id})
                  : record.languages.length ? record.languages.join(', ') : t('unknownLanguage')}</span></p>
              {record.source === 'civil_comments'
                ? <p>{t('civilIdentifiers', {article: record.article_id ?? t('unknownIdentifier'),
                  publication: record.publication_id ?? t('unknownIdentifier')})}</p>
                : record.source === 'lemmy_fixture'
                ? <p className={styles.hint}>{t('fixtureReference', {record: new URL(record.reference).pathname,
                  thread: record.thread_reference ? new URL(record.thread_reference).pathname : new URL(record.reference).pathname})}</p>
                : record.source !== 'fictional'
                ? <div className={styles.recordLinks}>
                  <a href={record.reference} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{record.source === 'wikimedia' ? t('wikiSourcePage') : t('recordLink', {index: index + 1})} ↗</a>
                  {record.thread_reference && <a href={record.thread_reference} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{t('threadLink')} ↗</a>}
                </div>
                : <details><summary>{t('documentEvidence.document', {number: index + 1})}</summary>
                  <p className={styles.exampleText}>{record.text}</p></details>}
              {analysis?.evidence_rows.includes(index) && <span className={styles.hint}>{t('inAnalysis')}</span>}
            </li>)}
          </ol>
        </details>
        <ResearchInterpretation result={result} />
        {analysis && <DiscussionEvidence analysis={analysis} />}
        <section className={styles.future} aria-labelledby="topic-future-heading">
          <h3 id="topic-future-heading">{t('methodology')}</h3>
          <p>{t(dataset ? 'civilMethodology' : scope.source === 'wikimedia' ? 'wikiMethodology' : scope.source === 'lemmy_fixture' ? 'ai.contemporaryLimits' : analysis ? 'methodologyFictional' : 'futureHelp')}</p>
        </section>
      </details>
    </ResearchResultLayout>
  );
}

function ResearchInterpretation({result}: {result: ResearchResult}) {
  const t = useTranslations('TopicResearch');
  const locale = useLocale();
  const analysis = result.discussion_analysis;
  const doc = result.source_document;
  const dataset = result.dataset_document;
  const count = analysis?.evidence_rows.length ?? 0;
  const date = new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeZone: 'UTC'});
  const number = new Intl.NumberFormat(locale);
  const formatDay = (value: string) => date.format(new Date(value));
  const list = new Intl.ListFormat(locale, {style: 'long', type: 'conjunction'});
  const source = doc ? result.scope.query : t(result.scope.source);
  const signals = analysis?.expression_signals;
  const counts = signals ? {...signals.emotions, ...signals.needs, ...signals.experiences} : null;
  const found = counts ? Object.values(expressionCategories).flat().filter(name => counts[name] > 0)
    .map(name => t('claimSignal', {signal: t(`signals.${name}`), count: counts[name]})) : [];
  const topics = analysis?.topics;
  const diagnostics = topics ? topicEvidence(topics) : null;
  const agreement = topics?.agreement;
  return (
    <section className={`${styles.panel} ${styles.interpretation}`} aria-labelledby="interpretation-heading">
      <h3 id="interpretation-heading">{t('interpretation')}</h3>
      <h4>{t('observedEvidence')}</h4>
      <p>{dataset ? t('civilClaim', {matched: result.retrieved, examined: dataset.examined,
        eligible: dataset.eligible, selected: result.records.length}) :
        t('claimScope', {source, first: formatDay(result.scope.start_date), last: formatDay(result.scope.end_date),
          eligible: result.records.length, checked: result.retrieved})}</p>
      {analysis && <>
        <h4>{t('exploratoryEvidence')}</h4>
        <p>{t('claimDenominator', {count})}</p>
        {topics && diagnostics ? <>
          <p>{t('fixedTopics')}</p>
          {Object.entries(topics.methods).map(([method, value]) => (
            <p key={method}>{t('claimTopics', {method: methodTitle(method),
              sizes: list.format(value.groups.map(group => number.format(group.size))), unassigned: value.unassigned, count})}</p>
          ))}
          {diagnostics.uneven.length > 0 &&
            <p>{t('unevenTopics', {methods: list.format(diagnostics.uneven.map(methodTitle))})}</p>}
          {agreement?.ari != null
            ? <p>{t('agreementEvidence', {score: new Intl.NumberFormat(locale, {maximumFractionDigits: 4}).format(agreement.ari),
              count: agreement.common_assigned})} {diagnostics.weakAgreement && t('weakAgreementEvidence')}</p>
            : <p>{t('noAgreementEvidence')}</p>}
          {diagnostics.limitedTerms && <p>{t('limitedTopicTerms')}</p>}
          {topics.separation && Object.entries(topics.separation).map(([method, score]) =>
            <p key={method}>{score === null ? t('documentEvidence.separationUnavailable', {method: methodTitle(method)}) :
              t('documentEvidence.separation', {method: methodTitle(method), score: number.format(score),
                count: topics.methods[method as 'nmf' | 'minilm']!.groups.reduce((sum, group) => sum + group.size, 0)})}</p>)}
          {diagnostics.weakSeparation.length > 0 && <p>{t('documentEvidence.weakSeparation',
            {methods: list.format(diagnostics.weakSeparation.map(methodTitle))})}</p>}
          {diagnostics.iterationLimit && <p>{t('iterationLimit')}</p>}
        </> : <p>{t(`topicStatuses.${analysis.topics_status}`)}</p>}
        <h4>{t('expressionEvidence')}</h4>
        <p>{count > 0 ? found.length ? t('claimSignals', {summary: list.format(found), count}) : t('claimNoSignals', {count})
          : t('noAnalysisText')}</p>
        <p>{t('expressionBoundary')}</p>
      </>}
      {dataset && <>
        <h4>{t('evidenceLimits')}</h4>
        <p>{t('civilContextLimit')}</p>
      </>}
      {!dataset && <p>{t('claimTime')}</p>}
      {dataset && <p className={styles.recordLinks}>
        <a href={dataset.source} target="_blank" rel="noopener noreferrer">{t('civil_comments')}</a>
        <a href={civilDistribution} target="_blank" rel="noopener noreferrer">{dataset.artifact}</a>
        <a href={dataset.license_url} target="_blank" rel="noopener noreferrer">{dataset.license}</a>
      </p>}
      {doc && <p className={styles.recordLinks}>
        <a href={doc.page} target="_blank" rel="noopener noreferrer">{t('wikiSourcePage')}</a>
        <a href={doc.history} target="_blank" rel="noopener noreferrer">{t('wikiHistory')}</a>
        <a href={doc.license_url} target="_blank" rel="noopener noreferrer">{doc.license}</a>
      </p>}
      {result.records.length > 0 && <p><a href="#topic-explorer-heading">{t('interpretationEvidence')}</a></p>}
    </section>
  );
}
