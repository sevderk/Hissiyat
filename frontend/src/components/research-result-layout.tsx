import type {ComponentProps, ReactNode} from 'react';
import {useLocale, useTranslations} from 'next-intl';
import {ResultLead} from './result-lead';

export function ResearchResultLayout({lead, children, caution, measurementNote, details, statistics, next, interpretation, className = ''}: {
  lead: ComponentProps<typeof ResultLead>; children?: ReactNode; caution?: ReactNode; details?: ReactNode;
  measurementNote?: ReactNode; statistics?: ReactNode; next?: ReactNode; interpretation?: ReactNode; className?: string;
}) {
  const t = useTranslations('ResultPresentation');
  const turkish = useLocale() === 'tr';
  return <section className={`study-result study-run-content ${className}`} aria-labelledby={lead.id}>
    <ResultLead {...lead} />
    {children}
    {measurementNote && <div className="result-measurement-note">{measurementNote}</div>}
    {caution && <div className="result-caution">
      <h3>{t('limitations')}</h3>
      <div>{caution}</div>
    </div>}
    {next && <nav className="result-next" aria-label={t('continue')}><h3>{t('continue')}</h3>{next}</nav>}
    {statistics && <details className="product-disclosure result-details">
      <summary>{turkish ? 'Ayrıntılı istatistikler' : 'Detailed statistics'}</summary>
      <div className="result-details-body">{statistics}</div>
    </details>}
    {interpretation && <details className="product-disclosure result-ai">
      <summary>{t('optionalAI')}</summary>
      {interpretation}
    </details>}
    {details && <details className="product-disclosure result-details">
      <summary>{measurementNote ? (turkish ? 'Yöntem ve kaynaklar' : 'Methodology and sources') : t('details')}</summary>
      <div className="result-details-body">{details}</div>
    </details>}
  </section>;
}

export function ResultMetrics({items}: {items: {label: string; value: string; note?: string}[]}) {
  return <dl className="result-metrics">
    {items.map(item => <div key={item.label}>
      <dt>{item.label}</dt>
      <dd>{item.value}{item.note && <small>{item.note}</small>}</dd>
    </div>)}
  </dl>;
}
