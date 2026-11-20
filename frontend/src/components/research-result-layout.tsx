import type {ComponentProps, ReactNode} from 'react';
import {useTranslations} from 'next-intl';
import {ResultLead} from './result-lead';

export function ResearchResultLayout({lead, children, caution, details, next, interpretation, className = ''}: {
  lead: ComponentProps<typeof ResultLead>; children?: ReactNode; caution?: ReactNode; details?: ReactNode;
  next?: ReactNode; interpretation?: ReactNode; className?: string;
}) {
  const t = useTranslations('ResultPresentation');
  return <section className={`study-result study-run-content ${className}`} aria-labelledby={lead.id}>
    <ResultLead {...lead} />
    {children}
    {caution && <div className="result-caution">
      <h3>{t('limitations')}</h3>
      <div>{caution}</div>
    </div>}
    {next && <nav className="result-next" aria-label={t('continue')}><h3>{t('continue')}</h3>{next}</nav>}
    {details && <details className="product-disclosure result-details">
      <summary>{t('details')}</summary>
      <div className="result-details-body">{details}</div>
    </details>}
    {interpretation && <details className="product-disclosure result-ai">
      <summary>{t('optionalAI')}</summary>
      {interpretation}
    </details>}
  </section>;
}
