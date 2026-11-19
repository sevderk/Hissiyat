import {useFormatter, useTranslations} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {ResearchInterpretationAI} from './research-interpretation';
import {VoteChart} from './vote-chart';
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
  return <>
    <section className="product-result-card" aria-labelledby="polis-observation">
      <h2 id="polis-observation">{t('what')}</h2>
      <p>{t('polisStatement')}</p>
      <VoteChart />
      <p>{t('selection')}</p>
      <details className="product-disclosure"><summary>{t('details')}</summary>
        <p>{t('polisGap')}</p><p>{t('attribution')}</p>
        <p className="product-source-links"><a href={polisSource}>{t('archiveSource')}</a> <a href={polisCaseStudy}>{t('study')}</a> <a href={polisLicense}>CC BY 4.0</a></p>
      </details>
      <p className="product-note"><strong>{t('limit')}</strong> {t('polisLimits')}</p>
      {interactive && <a className="product-text-link" href="#ai-research-interpretation">{t('interpretResult')} ↓</a>}
    </section>
    {interactive && <div className="product-ai"><ResearchInterpretationAI input={{source: 'polis_case'}} /></div>}
  </>;
}

export function CommentsCase({interactive}: {interactive: boolean}) {
  const t = useTranslations('Product');
  const labels = useTranslations('TopicResearch.policyComparison');
  const format = useFormatter();
  return <>
    <p className="product-lede">{t('commentsObservation')}</p>
    <div className="product-comments-grid">{(['wages', 'job_opportunities'] as const).map(question => {
      const sample = comparison.questions[question].updated;
      const count = sample.documents_with_expressions;
      const total = sample.analyzed;
      return <section className="product-result-card" key={question} aria-label={labels(question)}>
        <h2>{labels(question)}</h2>
        <p>{t('documentCount', {count: total})}</p>
        <figure className="product-expression">
          <figcaption>{t('matched')} <strong>{t('expressionCount', {matched: count, total})}</strong></figcaption>
          <div className="vote-track" aria-hidden="true"><span className="vote-agree" style={{flex: count}} /><span className="vote-pass" style={{flex: total - count}} /></div>
        </figure>
        <p>{t('ari')} <strong>{format.number(sample.topics.agreement.ari, {maximumFractionDigits: 4})}</strong></p>
        {interactive && <div className="product-ai"><ResearchInterpretationAI input={{source: 'historical', question}} id={`case-ai-${question}`} /></div>}
      </section>;
    })}</div>
    <p className="product-note"><strong>{t('limit')}</strong> {t('commentsLimit')}</p>
    <p className="product-source-links"><a href={comparison.dataset.source}>Civil Comments / Jigsaw</a> <a href={comparison.dataset.license_url}>CC0 1.0</a> <Link href="/methods#historical-methods">{t('details')}</Link></p>
  </>;
}
