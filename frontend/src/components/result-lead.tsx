import {useTranslations} from 'next-intl';

export function ResultLead({id, question, answer, scope, badge, questionAsHeading = false}: {
  id: string; question: string; answer: string; scope?: string; badge?: string; questionAsHeading?: boolean;
}) {
  const t = useTranslations('ResultPresentation');
  return <header className="result-lead">
    {badge && <span className="product-tag">{badge}</span>}
    {questionAsHeading ? <h1 className="result-question-label">{question}</h1> : <p className="result-question-label">{question}</p>}
    <h2 id={id}><span className="sr-only">{t('answer')}. </span>{answer}</h2>
    {scope && <p className="result-scope">{scope}</p>}
  </header>;
}
