import type {ComponentProps, ReactNode} from 'react';
import {ResultLead} from './result-lead';

export function ResearchResultLayout({lead, children, interpretation, className = ''}: {
  lead: ComponentProps<typeof ResultLead>; children: ReactNode; interpretation?: ReactNode; className?: string;
}) {
  return <section className={`study-result study-run-content ${className}`} aria-labelledby={lead.id}>
    <ResultLead {...lead} />
    {children}
    {interpretation}
  </section>;
}
