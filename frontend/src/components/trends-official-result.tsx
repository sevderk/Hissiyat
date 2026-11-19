import {useFormatter, useLocale, useTranslations} from 'next-intl';
import type {OfficialTrendsResult} from '@/lib/trends-research';
import {ResultLead} from './result-lead';
import styles from './topic-research.module.css';

export function TrendsOfficialResult({data}: {data: OfficialTrendsResult}) {
  const t = useTranslations('TopicResearch.officialTrends');
  const r = useTranslations('ResultPresentation');
  const locale = useLocale();
  const format = useFormatter();
  const date = (value: string) => format.dateTime(new Date(value + 'T00:00:00Z'), {dateStyle: 'medium', timeZone: 'UTC'});
  const geography = new Intl.DisplayNames(locale, {type: 'region'}).of(data.requested_geography) ?? data.requested_geography;
  const summary = data.summary;

  return (
    <section className={styles.results} aria-labelledby="official-trends-result">
      <ResultLead id="official-trends-result" question={r('trendQuestion', {term: data.term})}
        badge={t(data.source === 'fictional_trends_research' ? 'fixture' : 'source')}
        scope={t('requested', {geography, start: data.start_month, end: data.end_month})}
        answer={summary ? [t(summary.direction), t('measurement'), t('limits')].join(' ') : t('withheld')} />
      <details className={`product-disclosure ${styles.coverage}`}>
        <summary>{r('details')} · {t('summaryOnly')}</summary>
        <p>{t('points', {count: data.point_count})}</p>
        {summary ? <>
          <p>{t('observedScope', {cadence: t(summary.cadence), start: date(summary.first_period), end: date(summary.last_period)})}</p>
          <p>{t('pointStates', {nonzero: summary.nonzero, zero: summary.ambiguous_zero,
            missing: summary.missing, suppressed: summary.suppressed})}</p>
          <p>{summary.peak_period ? t('peak', {day: date(summary.peak_period), count: summary.peak_ties}) : t('noPeak')}</p>
        </> : <>
          <p>{t('shape', {date: t(data.date_kind ?? 'unknown'), value: t(data.value_kind ?? 'unknown')})}</p>
          {data.metadata_fields.length > 0 && <p>{t('detectedFields', {fields: data.metadata_fields.join(', ')})}</p>}
        </>}
      </details>
    </section>
  );
}
