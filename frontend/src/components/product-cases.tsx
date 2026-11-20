import {useTranslations} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {ResearchInterpretationAI} from './research-interpretation';
import {VoteChart} from './vote-chart';
import {ResearchResultLayout} from './research-result-layout';
import {polisCaseStudy, polisLicense} from '@/lib/polis-research';
import {polisSource} from '@/lib/research-interpretation';
import comparison from '@/lib/civil-comparison-data.json';

export function PolisCase({interactive}: {interactive: boolean}) {
  const t = useTranslations('Product');
  const r = useTranslations('ResultPresentation');
  return <ResearchResultLayout lead={{id: 'polis-question', question: r('polisQuestion'), answer: r('polisAnswer'),
    scope: r('archiveDate'), badge: t('verified')}}
    interpretation={interactive && <ResearchInterpretationAI caseId="polis" />}>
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
  </ResearchResultLayout>;
}

export function CommentsCase() {
  const t = useTranslations('Product');
  const r = useTranslations('ResultPresentation');
  const labels = useTranslations('TopicResearch.policyComparison');
  const ai = useTranslations('TopicResearch.ai');
  return <ResearchResultLayout lead={{id: 'historic-comments-question', question: r('commentsQuestion'),
    answer: r('commentsAnswer'), scope: t('commentsSubtitle'), badge: t('historical')}}>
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
      </section>;
    })}</div>
    <details className="product-disclosure"><summary>{r('details')}</summary>
      <p>{t('commentsLimit')}</p>
      <p className="product-source-links"><a href={comparison.dataset.source}>Civil Comments / Jigsaw</a> <a href={comparison.dataset.license_url}>CC0 1.0</a> <Link href="/methods#historical-methods">{t('details')}</Link></p>
    </details>
    <p id="civil-ai-status" className="entry-note">{ai('errors.interpretation_not_supported')}</p>
  </ResearchResultLayout>;
}
