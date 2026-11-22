'use client';

import {useLocale} from 'next-intl';
import {wikiCopy, type WikiResolutionSlot} from '@/lib/wiki-pageviews';

export function WikiArticleSelection({slot, fieldId, selected, onSelect}: {
  slot?: WikiResolutionSlot; fieldId: string; selected?: number; onSelect(pageId: number): void;
}) {
  const copy = wikiCopy[useLocale() === 'tr' ? 'tr' : 'en'].resolution;
  if (!slot) return null;
  if (slot.status === 'resolved') return <p id={fieldId + '-resolution'}>
    {copy.identity} · <a className="entry-link" href={slot.article.article_url} target="_blank" rel="noreferrer">{slot.article.title}</a>
  </p>;
  const guidance = copy[slot.reason] + ' ' + (slot.status === 'choice_required' ? copy.choose : copy.change);
  if (slot.status === 'not_found') return <p id={fieldId + '-resolution'} className="study-error" role="alert">{guidance}</p>;
  return <div className="entry-note" data-testid="wiki-article-choices" data-article-field={slot.field}
    role="radiogroup" aria-labelledby={fieldId + '-resolution'}>
    <p id={fieldId + '-resolution'}>{guidance}</p>
    <ul>
      {slot.candidates?.map(candidate => <li key={candidate.page_id}>
        <label className="study-consent"><input type="radio" name={fieldId + '-candidate'} value={candidate.page_id}
          checked={selected === candidate.page_id} onChange={() => onSelect(candidate.page_id)} />
          <span>{candidate.title}{candidate.description && <><br />{candidate.description}</>}</span>
        </label>
      </li>)}
    </ul>
  </div>;
}
