import {useTranslations} from 'next-intl';

export function ResultLead({id, question, answer, scope, badge}: {
  id: string; question: string; answer: string; scope?: string; badge?: string;
}) {
  const t = useTranslations('ResultPresentation');
  return <header className="result-lead">
    {badge && <span className="product-tag">{badge}</span>}
    <p className="result-question-label">{t('question')}</p>
    <h2 id={id}>{question}</h2>
    {scope && <p className="result-scope">{scope}</p>}
    <p className="result-prose"><span className="sr-only">{t('answer')}. </span>{answer}</p>
  </header>;
}
