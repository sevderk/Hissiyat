'use client';

import {useLocale} from 'next-intl';
import type {WikiEditActivity} from '@/lib/wiki-pageviews';

export function WikiEditBurstStrip({
  activity,
  articleTitle,
  activeDate,
  onSelectDate,
}: {
  activity?: WikiEditActivity | null;
  articleTitle?: string;
  activeDate?: string;
  onSelectDate?: (isoDate: string) => void;
}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  if (!activity || !activity.daily.length) return null;

  const number = new Intl.NumberFormat(language);
  const fullDate = new Intl.DateTimeFormat(language, {dateStyle: 'medium', timeZone: 'UTC'});
  const fmt = (iso: string) => fullDate.format(new Date(iso + 'T00:00:00Z'));
  const maxEdits = Math.max(1, activity.peak_edits);
  const isBurst = activity.peak_edits >= 3 && activity.peak_ratio >= 2.5;
  const activeIso = activeDate ? activeDate.slice(0, 10) : '';

  return (
    <section className="product-result-card wiki-edit-strip" aria-label={language === 'tr' ? 'Düzenleme Hareketliliği' : 'Edit Activity'}>
      <div className="wiki-edit-strip-head">
        <div>
          <h3>
            {language === 'tr' ? 'Düzenleme Hareketliliği' : 'Edit Activity'}
            {articleTitle ? ` · ${articleTitle}` : ''}
          </h3>
          <p className="wiki-edit-strip-summary">
            {activity.total_edits === 0
              ? (language === 'tr'
                ? 'Bu dönem boyunca maddede kayıtlı revizyon değişikliği yok.'
                : 'No recorded revisions on this article during the selected window.')
              : (language === 'tr'
                ? `Toplam ${number.format(activity.total_edits)}${activity.truncated ? '+' : ''} düzenleme (${number.format(activity.active_days)} aktif gün)` +
                  (activity.peak_day ? ` · En yoğun gün: ${fmt(activity.peak_day)} (${number.format(activity.peak_edits)} düzenleme)` : '')
                : `${number.format(activity.total_edits)}${activity.truncated ? '+' : ''} total edits across ${number.format(activity.active_days)} active days` +
                  (activity.peak_day ? ` · Peak day: ${fmt(activity.peak_day)} (${number.format(activity.peak_edits)} edits)` : ''))}
          </p>
        </div>
        {isBurst && (
          <span className="wiki-edit-burst-badge">
            {language === 'tr'
              ? `Düzenleme Patlaması · ${activity.peak_ratio}×`
              : `Edit Burst · ${activity.peak_ratio}×`}
          </span>
        )}
      </div>

      {activity.total_edits > 0 && (
        <div
          className="wiki-edit-bars"
          role="list"
          aria-label={language === 'tr' ? 'Günlük revizyon çubukları' : 'Daily revision bars'}
        >
          {activity.daily.map(day => {
            const pct = day.edits > 0 ? Math.max(10, Math.round((day.edits / maxEdits) * 100)) : 0;
            const isPeak = activity.peak_day === day.date && day.edits > 0;
            const isSelected = activeIso === day.date;
            const label = `${fmt(day.date)}: ${number.format(day.edits)} ${language === 'tr' ? 'düzenleme' : 'edits'}`;
            return (
              <button
                key={day.date}
                type="button"
                role="listitem"
                className={`wiki-edit-bar-slot${isPeak ? ' is-peak' : ''}${isSelected ? ' is-selected' : ''}`}
                title={label}
                aria-label={label}
                onClick={() => onSelectDate?.(day.date)}
              >
                <span className="wiki-edit-bar-fill" style={{height: `${pct}%`}} />
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
