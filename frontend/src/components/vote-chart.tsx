'use client';

import {useState} from 'react';
import {useFormatter, useTranslations} from 'next-intl';
import votes from '@/lib/polis-case.json';

const responses = ['agree', 'disagree', 'pass'] as const;

export function VoteChart({compact = false}: {compact?: boolean}) {
  const t = useTranslations('Product');
  const format = useFormatter();
  const [active, setActive] = useState<(typeof responses)[number]>('agree');
  const percent = (response: typeof active) => format.number(votes[response] / votes.responses,
    {style: 'percent', maximumFractionDigits: 1});
  return <figure className={compact ? 'vote-chart vote-compact' : 'vote-chart'}>
    <figcaption><span>{t('voteLabel')}</span><strong>{t('votes', {count: votes.responses})}</strong></figcaption>
    {compact ? <div className="vote-track" aria-hidden="true">
      {responses.map(key => <span key={key} className={`vote-${key}`} style={{flex: votes[key]}} />)}
    </div> : <div className="vote-track" aria-label={t('voteLabel')}>
      {responses.map(key => <button key={key} type="button" className={`vote-${key}`} style={{flex: votes[key]}}
        aria-pressed={key === active} aria-label={`${t(key)} · ${votes[key]} · ${percent(key)}`}
        onFocus={() => setActive(key)} onClick={() => setActive(key)} onPointerEnter={() => setActive(key)} />)}
    </div>}
    <ul className="vote-legend">
      {responses.map(key => <li key={key}><i aria-hidden="true" className={`vote-${key}`} /><span>{t(key)}</span><b>{format.number(votes[key])}</b></li>)}
    </ul>
    {!compact && <p className="vote-readout" aria-live="polite">{t(active)} · {format.number(votes[active])}/{format.number(votes.responses)} · {percent(active)}</p>}
  </figure>;
}
