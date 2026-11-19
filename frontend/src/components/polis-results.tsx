import {useLocale, useTranslations} from 'next-intl';
import {polisCaseStudy, type PolisResult} from '@/lib/polis-research';
import styles from './topic-research.module.css';

export function PolisResults({result}: {result: PolisResult}) {
  const t = useTranslations('TopicResearch.opinion');
  const locale = useLocale();
  const {scope, polis_document: doc} = result;
  const utc = new Intl.DateTimeFormat(locale, {dateStyle: 'medium', timeZone: 'UTC'});
  const date = (day: string) => utc.format(new Date(day));
  return <section className={styles.results} aria-labelledby="polis-results-heading">
    <header className={styles.resultHeader}>
      <div><h2 id="polis-results-heading">{t('heading')}</h2>
        <p>{scope.query} · {date(scope.start_date)} – {date(scope.end_date)} UTC</p></div>
      <span>{t(doc.fictional ? 'fictional' : 'historical')}</span>
    </header>
    <dl className={styles.metrics}>
      <div><dt>{t('examined')}</dt><dd>{doc.examined}</dd></div>
      <div><dt>{t('eligible')}</dt><dd>{doc.eligible}</dd></div>
      <div><dt>{t('selected')}</dt><dd>{doc.selected.length}</dd></div>
      <div><dt>{t('respondents')}</dt><dd>{doc.respondents}</dd></div>
    </dl>
    <p>{t('denominators')}</p>
    <p>{t('limits')}</p>
    {doc.source && doc.license && <p>{t('attribution')}{' · '}
      <a href={doc.source} referrerPolicy="no-referrer" target="_blank" rel="noopener noreferrer">{t('source')}</a>{' · '}
      <a href={polisCaseStudy} referrerPolicy="no-referrer" target="_blank" rel="noopener noreferrer">{t('caseStudy')}</a>{' · '}
      <a href={doc.license} referrerPolicy="no-referrer" target="_blank" rel="noopener noreferrer">CC BY 4.0</a></p>}
    {doc.selected.length === 0 ? <p>{t('empty')}</p> : <ol className={styles.explorer} aria-label={t('statements')}>
      {doc.selected.map(row => <li key={row.id}>
        <h3>{t('statement', {id: row.id})} · <time dateTime={row.published_at}>{date(row.published_at)} UTC</time></h3>
        <blockquote lang="en" className={styles.evidenceQuote}>{row.text}</blockquote>
        <p>{row.counts ? t('counts', row.counts) : t(row.vote_status === 'small_sample' ? 'smallSample' : 'unverified')}</p>
      </li>)}
    </ol>}
  </section>;
}
