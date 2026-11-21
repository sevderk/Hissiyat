'use client';

import {useState} from 'react';
import {useLocale} from 'next-intl';
import {allowedFocus, followUps, type SeriesAnalysis, type SeriesDecision} from '@/lib/series-analysis';
import {workspaceRequest} from '@/lib/research-workspace';

const copy = {
  tr: {
    title: 'Dönem analizi', measured: 'Doğrulanmış gözlem', mean: 'Ortalama', median: 'Medyan',
    total: 'Toplam', peak: 'Zirve', trough: 'En düşük', used: 'Kullanılan / seçilen dönem',
    start: 'İlk 7 gün', end: 'Son 7 gün', delta: 'Ortalama farkı', percent: 'Göreli değişim',
    zero: 'İlk pencerenin ortalaması sıfır. Yüzde değişimi tanımsız.',
    unavailable: {cadence: '7 günlük karşılaştırma için günlük seri gerekir.', short: 'Çakışmayan pencereler için en az 14 gün gerekir.',
      gaps: 'İlk veya son 7 günün tamamında kullanılabilir gözlem yok.'},
    unusual: 'Olağandışı günlük değişimler', threshold: 'Ardışık kullanılabilir günlerin mutlak farkı için eşik',
    sustained: 'Son üç tam haftanın ortalamaları', rising: 'Ardışık artış', falling: 'Ardışık düşüş', mixed: 'Tek yönlü hareket yok',
    aligned: 'Ortak kullanılabilir dönemler', alignedDelta: 'İlk seri eksi ikinci seri', absolute: 'Mutlak toplam fark', gaps: 'Eksik veya kapsam dışı dönemler',
    index: 'endeks puanı', views: 'görüntüleme', ai: 'AI araştırma analizi', activate: 'Yerel AI ile odak öner',
    pending: 'Yerel model inceliyor…', failed: 'Yerel AI analizi kullanılamadı. Ölçüm özeti yukarıda.',
    noQuality: 'Yerel modelin deterministik özete göre ek yararı doğrulanmadı.',
    interpretation: 'Temkinli yorum', follow: 'Takip sorusu',
    focus: {coverage: 'Kapsam eksikleri yorumu sınırlar.', zero_baseline: 'Sıfır tabanı yüzde karşılaştırmasını sınırlar.',
      difference: 'Karşılaştırma ortak ölçülen dönemlerle sınırlı.', sustained: 'Tam haftaların hareketi süreklilik hakkında ipucu verir.',
      unusual: 'Keskin hareketin tek başına kalıp kalmadığı incelenebilir.', windows: 'Uç pencereler dönemin iki bölümünü karşılaştırır.',
      flat: 'Ölçülen dönemlerde bu seride değişim görülmedi.', descriptive: 'Ölçülen kapsama bağlı betimsel özeti kullanın.'},
    questions: {repeat_complete: 'Eksiksiz bir aralıkta bulgu tekrar ediyor mu?', choose_nonzero_window: 'Sıfır olmayan başlangıçla ölçülen fark ne olur?',
      repeat_aligned: 'Aynı ölçüm kapsamındaki başka bir dönemde fark sürüyor mu?', check_adjacent_weeks: 'Hareket komşu haftalarda da devam ediyor mu?',
      check_adjacent_days: 'Komşu günlerde de benzer büyüklükte değişim var mı?', extend_period: 'Daha uzun bir aralıkta da seri sabit mi?',
      collect_more: 'Daha geniş ve eksiksiz bir dönem hangi farkları gösteriyor?'},
  },
  en: {
    title: 'Period analysis', measured: 'Verified observation', mean: 'Mean', median: 'Median',
    total: 'Total', peak: 'Peak', trough: 'Lowest', used: 'Used / selected periods',
    start: 'First 7 days', end: 'Last 7 days', delta: 'Mean difference', percent: 'Relative change',
    zero: 'The first window mean is zero. Percent change is undefined.',
    unavailable: {cadence: 'Seven-day comparisons require daily data.', short: 'Non-overlapping windows require at least 14 days.',
      gaps: 'The first or last seven days lack complete usable observations.'},
    unusual: 'Unusually large daily changes', threshold: 'Absolute-change threshold for consecutive usable days',
    sustained: 'Means of the last three complete weeks', rising: 'Consecutive increases', falling: 'Consecutive decreases', mixed: 'No consistent direction',
    aligned: 'Periods usable for both series', alignedDelta: 'First series minus second series', absolute: 'Absolute difference in totals', gaps: 'Missing or excluded periods',
    index: 'index points', views: 'pageviews', ai: 'AI research analysis', activate: 'Ask local AI to suggest a focus',
    pending: 'Local model is reviewing…', failed: 'Local AI analysis was unavailable. The measured summary is above.',
    noQuality: 'The local model has yet to demonstrate added value over the deterministic summary.',
    interpretation: 'Cautious interpretation', follow: 'Follow-up question',
    focus: {coverage: 'Coverage gaps limit the interpretation.', zero_baseline: 'A zero baseline limits relative comparison.',
      difference: 'The comparison applies only to shared measured periods.', sustained: 'The complete-week movements indicate whether change continues.',
      unusual: 'It is worth checking whether the sharp move was isolated.', windows: 'The endpoint windows compare two parts of this period.',
      flat: 'This series showed no variation across its measured periods.', descriptive: 'Use the descriptive summary within its measured coverage.'},
    questions: {repeat_complete: 'Does the finding recur in a complete interval?', choose_nonzero_window: 'What difference is observed with a nonzero baseline?',
      repeat_aligned: 'Does the difference persist in another period under the same measurement scope?', check_adjacent_weeks: 'Does the movement continue in adjacent weeks?',
      check_adjacent_days: 'Do adjacent days show changes of similar size?', extend_period: 'Is the series also flat over a longer interval?',
      collect_more: 'What differences appear in a larger complete interval?'},
  },
};

export function SeriesAnalysisPanel({analysis, labels, runId, saved}: {
  analysis: SeriesAnalysis; labels: string[]; runId: string; saved?: SeriesDecision;
}) {
  const language = useLocale() === 'tr' ? 'tr' : 'en';
  const t = copy[language];
  const [decision, setDecision] = useState(saved);
  const [status, setStatus] = useState<'idle' | 'busy' | 'failed'>('idle');
  const number = new Intl.NumberFormat(language, {maximumFractionDigits: 2});
  const format = (value: number | null) => value === null ? '—' : number.format(value);
  const unit = analysis.unit === 'pageviews' ? t.views : t.index;
  const date = new Intl.DateTimeFormat(language, {dateStyle: 'medium', timeZone: 'UTC'});
  const day = (value: string) => date.format(new Date(value));
  const verified = decision?.run_id === runId && decision.model === 'hissiyat-qwen3-1.7b'
    && Object.hasOwn(followUps, decision.focus) && followUps[decision.focus] === decision.follow_up && allowedFocus(decision.focus, analysis);
  async function ask() {
    setStatus('busy');
    try {
      const result = await workspaceRequest<SeriesDecision>(`runs/${runId}/series-interpretation`, {method: 'POST', signal: AbortSignal.timeout(165000)});
      if (result.run_id !== runId || result.model !== 'hissiyat-qwen3-1.7b' || !Object.hasOwn(followUps, result.focus)
        || followUps[result.focus] !== result.follow_up || !allowedFocus(result.focus, analysis)) throw new Error('invalid_model_output');
      setDecision(result); setStatus('idle');
    } catch {setStatus('failed');}
  }
  return <section className="product-result-card" aria-label={t.title} data-testid="measured-series-analysis">
    <h3>{t.title}</h3>
    <p className="entry-meta">{t.measured} · {unit}</p>
    {analysis.series.map((item, index) => <section key={index}>
      {labels[index] && <h4>{labels[index]}</h4>}
      <p>{t.used} {item.used}/{item.slots}{item.excluded > 0 && ` · ${t.gaps} ${item.excluded}`}</p>
      <p>{item.total !== null && `${t.total} ${format(item.total)} · `}{t.mean} {format(item.mean)} · {t.median} {format(item.median)}</p>
      {item.peak && item.trough && <p>{t.peak} {format(item.peak.value)} ({day(item.peak.date)}) · {t.trough} {format(item.trough.value)} ({day(item.trough.date)})</p>}
      {item.windows ? <div data-testid="measured-window-comparison">
        <p>{t.start} ({day(item.windows.first.start)} – {day(item.windows.first.end)}) {format(item.windows.first.mean)} · {t.end} ({day(item.windows.last.start)} – {day(item.windows.last.end)}) {format(item.windows.last.mean)} · {t.delta} {format(item.windows.difference)} {unit}
          {item.windows.relative_percent !== null && ` · ${t.percent} ${format(item.windows.relative_percent)}%`}</p>
        {analysis.unit === 'pageviews' && item.windows.first.mean === 0 && <p>{t.zero}</p>}
      </div> : item.window_unavailable && <p>{t.unavailable[item.window_unavailable]}</p>}
      {item.sustained && <p>{t.sustained} {item.sustained.weeks.map(week => format(week.mean)).join(' → ')} · {t[item.sustained.direction]}</p>}
      {item.daily_threshold !== null && <details className="product-disclosure">
        <summary>{t.unusual} · {item.unusual_count}</summary>
        <p>{t.threshold} ≥ {format(item.daily_threshold)} {unit}</p>
        {item.unusual.map(change => <p key={change.to}>{day(change.from)} → {day(change.to)} · {format(change.difference)} {unit}</p>)}
      </details>}
    </section>)}
    {analysis.aligned && <p><strong>{t.aligned} {analysis.aligned.days}</strong> · {t.alignedDelta} · {t.mean} {format(analysis.aligned.mean_difference)} {unit}
      {analysis.aligned.total_difference !== null && ` · ${t.total} ${format(analysis.aligned.total_difference)} ${unit} · ${t.absolute} ${format(Math.abs(analysis.aligned.total_difference))} ${unit}`}</p>}
    <section className="entry-note" aria-label={t.ai}>
      <h4>{t.ai}</h4>
      {verified && decision ? <><p>{t.interpretation} · {t.focus[decision.focus]}</p><p>{t.follow} · {t.questions[decision.follow_up]}</p></>
        : !analysis.ai_reviewed ? <p>{t.noQuality}</p>
        : !analysis.ai_available || status === 'failed' ? <p role={status === 'failed' ? 'alert' : undefined}>{t.failed}</p>
        : <button type="button" className="product-secondary" disabled={status === 'busy'} onClick={() => void ask()}>
          {status === 'busy' ? t.pending : t.activate}</button>}
    </section>
  </section>;
}
