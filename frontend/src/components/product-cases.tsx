import {useTranslations} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {ResearchInterpretationAI} from './research-interpretation';
import {VoteChart} from './vote-chart';
import {ResultLead} from './result-lead';
import {polisCaseStudy, polisLicense} from '@/lib/polis-research';
import {polisSource} from '@/lib/research-interpretation';
import comparison from '@/lib/civil-comparison-data.json';

export const csvWorkspace = '/?source=trends#topic-research';
export const simulationWorkspace = '/?source=simulation#topic-research';

export function CaseCards() {
  const t = useTranslations('Product');
  const cases = [
    {name: 'trend', kind: 'file', href: csvWorkspace, action: 'importCsv'},
    {name: 'polis', kind: 'verified', href: '/cases/polis', action: 'openCase'},
    {name: 'comments', kind: 'historical', href: '/cases/comments', action: 'openCase'},
  ] as const;
  return <div className="product-case-grid">
    {cases.map(({name, kind, href, action}) => <article key={name} className={`product-case product-case-${name}`}>
      <span className="product-tag">{t(kind)}</span>
      <h3>{t(`${name}Title`)}</h3>
      <p>{t(`${name}Short`)}</p>
      <small>{t(`${name}Subtitle`)}</small>
      <Link href={href} className="product-text-link">{t(action)} <span aria-hidden="true">↗</span></Link>
    </article>)}
  </div>;
}

export function SimulationLink() {
  const t = useTranslations('Product');
  return <article className="product-simulation">
    <div><span className="product-tag">{t('simulation')}</span><h2>{t('simTitle')}</h2><p>{t('simIntro')}</p></div>
    <Link className="product-secondary" href={simulationWorkspace}>{t('openSimulation')} <span aria-hidden="true">→</span></Link>
  </article>;
}

export function PolisCase({interactive}: {interactive: boolean}) {
  const t = useTranslations('Product');
  const r = useTranslations('ResultPresentation');
  return <>
    <ResultLead id="polis-question" question={r('polisQuestion')} answer={r('polisAnswer')} scope={r('archiveDate')} badge={t('verified')} />
    {interactive && <div className="product-ai"><ResearchInterpretationAI input={{source: 'polis_case'}} /></div>}
    <section className="product-result-card" aria-label={t('voteLabel')}>
      <VoteChart />
      <p>{r('polisPass')}</p>
      <details className="product-disclosure"><summary>{r('details')}</summary>
        <p>{t('selection')}</p>
        <p>{t('polisGap')}</p><p>{t('attribution')}</p>
        <p>{t('polisLimits')}</p>
        <p className="product-source-links"><a href={polisSource}>{t('archiveSource')}</a> <a href={polisCaseStudy}>{t('study')}</a> <a href={polisLicense}>CC BY 4.0</a></p>
      </details>
    </section>
  </>;
}

export function CommentsCase({interactive}: {interactive: boolean}) {
  const t = useTranslations('Product');
  const r = useTranslations('ResultPresentation');
  const labels = useTranslations('TopicResearch.policyComparison');
  return <>
    <ResultLead id="historic-comments-question" question={r('commentsQuestion')} answer={r('commentsAnswer')} badge={t('historical')} />
    <div className="product-comments-grid">{(['wages', 'job_opportunities'] as const).map(question => {
      const sample = comparison.questions[question].updated;
      const count = sample.documents_with_expressions;
      const total = sample.analyzed;
      return <section className="product-result-card" key={question} aria-label={labels(question)}>
        <h3>{labels(question)}</h3>
        <figure className="product-expression">
          <figcaption>{t('matched')} <strong>{t('expressionCount', {matched: count, total})}</strong></figcaption>
          <div className="vote-track" aria-hidden="true"><span className="vote-agree" style={{flex: count}} /><span className="vote-pass" style={{flex: total - count}} /></div>
        </figure>
        {interactive && <div className="product-ai"><ResearchInterpretationAI input={{source: 'historical', question}} id={`case-ai-${question}`} /></div>}
      </section>;
    })}</div>
    <details className="product-disclosure"><summary>{r('details')}</summary>
      <p>{t('commentsLimit')}</p>
      <p className="product-source-links"><a href={comparison.dataset.source}>Civil Comments / Jigsaw</a> <a href={comparison.dataset.license_url}>CC0 1.0</a> <Link href="/methods#historical-methods">{t('details')}</Link></p>
    </details>
  </>;
}
