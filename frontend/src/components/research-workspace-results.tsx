'use client';

import {useEffect, useMemo, useRef, useState} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {ResearchResultLayout} from './research-result-layout';
import {researchCopy} from '@/lib/research-copy';
import {TrendsStudyResultView} from './trends-study-result';
import {TrendsRelatedResult} from './trends-related-result';
import {trendsStudyCopy} from '@/lib/trends-study-copy';
import {TrendsCsvResults} from './trends-csv-results';
import {DiscussionResearchResult} from './topic-research';
import {ResearchInterpretationAI} from './research-interpretation';
import {projectResearchResult} from '@/lib/topic-research';
import {projectEvidencePackage, type EvidencePackage} from '@/lib/research-interpretation';
import {
  workspaceMessage, workspaceRequest,
  type Draft, type ExploreDraft, type HistoryMeta, type Run, type RunItem, type WorkspaceCopy,
} from '@/lib/research-workspace';
import {TextStudyResult} from './text-study';
import {textCopy} from '@/lib/text-study';
import {wikiCopy} from '@/lib/wiki-pageviews';
import {WikiComparisonResult, WikiPageviewsResult} from './wiki-pageviews';
import {CrossStudyResult} from './cross-study';
import {crossCopy} from '@/lib/cross-study';
import {LiveTrendsResultView, WikiTrendsResultView} from './trends-live';
import {liveTrendsCopy} from '@/lib/trends-live';
import {LiveCompareResultView} from './live-compare';
import {liveCompareCopy} from '@/lib/live-compare';
import {LiveDiscourseResultView} from './live-discourse';
import {liveDiscourseCopy} from '@/lib/live-discourse';
import {TextLabResultView} from './text-lab';
import {textLabCopy} from '@/lib/text-lab';
import {Unified360ResultView} from './unified-360';
import {unified360Copy} from '@/lib/unified-360';
import {ExportToolbar, ResearchExportProvider} from './export-toolbar';
import {HistoryComparePanel} from './history-compare';

const historyCopy = {
  tr: {
    saved: 'Kalıcı olarak kaydedildi',
    temporary: 'Geçici sonuç',
    save: 'Yerel geçmişe kaydet',
    consent: 'Soruyu, kaynak bilgilerini ve bu sonucu en fazla 30 gün bu bilgisayarda sakla.',
    searchPlaceholder: 'Konu, not veya etiket ara…',
    allTypes: 'Tümü',
    kind360: '360°',
    kindCompare: 'Karşılaştırma',
    kindTrends: 'Trends',
    kindWiki: 'Wikipedia',
    kindWikiTrends: 'Wiki+Trends',
    kindDiscourse: 'Çevrim İçi İnsan Söylemi',
    kindTextLab: 'Metin Lab',
    kindExplore: 'Explore CSV',
    allLanguages: 'Tüm diller',
    pinnedOnly: 'Yalnızca sabitlenenler',
    pin: 'Sabitle',
    unpin: 'Sabitlemeyi kaldır',
    editMeta: 'Not / Etiket',
    delete: 'Sil',
    compare: 'Karşılaştır',
    compareAction: 'Seçili 2 Kaydı Karşılaştır',
    clearCompare: 'Seçimi Temizle',
    selectedCount: '{count}/2 seçildi',
    customTitle: 'Özel başlık (isteğe bağlı)',
    noteLabel: 'Araştırmacı notu',
    tagsLabel: 'Etiketler (virgülle ayırın)',
    saveMeta: 'Kaydet',
    cancel: 'Vazgeç',
    savedSection: 'Yerel Geçmiş (PostgreSQL)',
    sessionSection: 'Oturum İçi Geçici Sonuçlar',
    noMatches: 'Filtrelere uyan kayıt bulunamadı.',
    pinnedBadge: 'Sabitlendi',
  },
  en: {
    saved: 'Saved to local history',
    temporary: 'Temporary result',
    save: 'Save to local history',
    consent: 'Keep the question, source details and this result on this computer for up to 30 days.',
    searchPlaceholder: 'Search topic, note, or tag…',
    allTypes: 'All',
    kind360: '360°',
    kindCompare: 'Compare',
    kindTrends: 'Trends',
    kindWiki: 'Wikipedia',
    kindWikiTrends: 'Wiki+Trends',
    kindDiscourse: 'Online Human Discourse',
    kindTextLab: 'Text Lab',
    kindExplore: 'Explore CSV',
    allLanguages: 'All languages',
    pinnedOnly: 'Pinned only',
    pin: 'Pin',
    unpin: 'Unpin',
    editMeta: 'Note / Tags',
    delete: 'Delete',
    compare: 'Compare',
    compareAction: 'Compare 2 Selected Runs',
    clearCompare: 'Clear Selection',
    selectedCount: '{count}/2 selected',
    customTitle: 'Custom title (optional)',
    noteLabel: 'Researcher note',
    tagsLabel: 'Tags (comma-separated)',
    saveMeta: 'Save',
    cancel: 'Cancel',
    savedSection: 'Local History (PostgreSQL)',
    sessionSection: 'Temporary Session Results',
    noMatches: 'No saved runs match these filters.',
    pinnedBadge: 'Pinned',
  },
};

function formatDate(value: string, locale: string, dateStyle: 'short' | 'medium' = 'medium') {
  return new Intl.DateTimeFormat(locale, {dateStyle, timeZone: 'UTC'}).format(new Date(value));
}

function formatTimestamp(value: string, locale: string) {
  return new Intl.DateTimeFormat(locale, {dateStyle: 'short', timeStyle: 'short'}).format(new Date(value));
}

type KindFilter = 'all' | 'unified_360' | 'compare_live' | 'trends' | 'wiki_pageviews' | 'wiki_trends' | 'discourse' | 'text_lab' | 'explore';

export function ResearchRunList({copy, savedPilot = false}: {copy: WorkspaceCopy; savedPilot?: boolean}) {
  const locale = useLocale();
  const language = locale === 'tr' ? 'tr' : 'en';
  const hCopy = historyCopy[language];
  const pilot = researchCopy[language].p1;

  const [savedItems, setSavedItems] = useState<RunItem[] | null>(null);
  const [sessionItems, setSessionItems] = useState<RunItem[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const [searchText, setSearchText] = useState('');
  const [kindFilter, setKindFilter] = useState<KindFilter>('all');
  const [langFilter, setLangFilter] = useState<'all' | 'tr' | 'en'>('all');
  const [pinnedOnly, setPinnedOnly] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [editNote, setEditNote] = useState('');
  const [editTags, setEditTags] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);

  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const compareRef = useRef<HTMLDivElement | null>(null);

  // Load durable history via GET /history with server-side filters
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams();
    if (searchText.trim()) params.set('q', searchText.trim());
    if (kindFilter !== 'all') params.set('kind', kindFilter);
    if (langFilter !== 'all') params.set('language', langFilter);
    if (pinnedOnly) params.set('pinned_only', '1');
    const qs = params.toString();
    const timer = setTimeout(() => {
      workspaceRequest<{runs: RunItem[]; total?: number; durable_history_configured?: boolean}>(
        qs ? `history?${qs}` : 'history',
        {method: 'GET', signal: controller.signal},
      ).then(data => {
        if (!controller.signal.aborted) {
          setSavedItems(data.runs);
          setProblem(null);
        }
      }).catch(error => {
        if (!controller.signal.aborted) {
          setSavedItems([]);
          setHistoryError(error.message);
        }
      });
    }, searchText ? 150 : 0);
    return () => {clearTimeout(timer); controller.abort();};
  }, [searchText, kindFilter, langFilter, pinnedOnly]);

  // Also load any unsaved in-memory session runs from GET /runs
  useEffect(() => {
    const controller = new AbortController();
    workspaceRequest<{runs: RunItem[]; history_error?: string}>('runs', {method: 'GET', signal: controller.signal})
      .then(data => {
        if (!controller.signal.aborted) {
          setSessionItems(data.runs.filter(item => !item.saved_at));
          if (data.history_error) setHistoryError(data.history_error);
        }
      })
      .catch(error => {
        if (!controller.signal.aborted) setProblem(error.message);
      });
    return () => controller.abort();
  }, []);

  const sourceLabel = (item: RunItem) => (
    item.source === 'unified_360' ? unified360Copy[language].badge
      : item.source === 'compare_live' ? liveCompareCopy[language].badge
      : item.source === 'wiki_pageviews' ? wikiCopy[language].source
      : item.source === 'wiki_explore' ? crossCopy[language].title
      : item.source === 'wiki_trends' ? liveTrendsCopy[language].wikiCross.badge
      : item.source === 'discourse' ? liveDiscourseCopy[language].badge
      : item.source === 'text_lab' ? textLabCopy[language].badge
      : item.source === 'text' ? textCopy[language].title
      : item.source === 'explore' ? 'Explore CSV'
      : item.source === 'trends_simulation' || item.fictional ? trendsStudyCopy[language].fiction
      : item.source === 'simulation' ? copy.simulation.title
      : copy.apiLabel
  );

  const filteredSessionItems = useMemo(() => {
    if (pinnedOnly) return [];
    const q = searchText.trim().toLowerCase();
    return sessionItems.filter(item => {
      if (kindFilter !== 'all' && item.source !== kindFilter) return false;
      if (q && !item.term.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [sessionItems, kindFilter, searchText, pinnedOnly]);

  const savedById = useMemo(() => new Map((savedItems ?? []).map(item => [item.id, item])), [savedItems]);
  const selectedPair: [RunItem, RunItem] | null = useMemo(() => {
    if (selectedIds.length !== 2) return null;
    const first = savedById.get(selectedIds[0]);
    const second = savedById.get(selectedIds[1]);
    return first && second ? [first, second] : null;
  }, [selectedIds, savedById]);

  function resortSaved(list: RunItem[]): RunItem[] {
    return [...list].sort((a, b) => {
      const pinDiff = Number(Boolean(b.meta?.pinned)) - Number(Boolean(a.meta?.pinned));
      if (pinDiff !== 0) return pinDiff;
      return String(b.saved_at ?? b.created_at).localeCompare(String(a.saved_at ?? a.created_at));
    });
  }

  async function togglePin(item: RunItem) {
    if (busyId) return;
    setBusyId(item.id);
    try {
      const nextPinned = !item.meta?.pinned;
      const updated = await workspaceRequest<RunItem>(`history/${item.id}`, {
        method: 'PATCH',
        data: {pinned: nextPinned},
      });
      setSavedItems(prev => {
        if (!prev) return prev;
        const replaced = prev.map(entry => entry.id === item.id ? updated : entry);
        return pinnedOnly && !nextPinned ? replaced.filter(entry => entry.id !== item.id) : resortSaved(replaced);
      });
    } catch (failure) {
      setHistoryError(failure instanceof Error ? failure.message : 'history_unavailable');
    } finally {
      setBusyId(null);
    }
  }

  function startEdit(item: RunItem) {
    setEditingId(item.id);
    setEditTitle(item.meta?.custom_title ?? '');
    setEditNote(item.meta?.note ?? '');
    setEditTags((item.meta?.tags ?? []).join(', '));
  }

  async function saveMeta(item: RunItem) {
    if (busyId) return;
    setBusyId(item.id);
    try {
      const tags = editTags.split(',').map(t => t.trim()).filter(Boolean).slice(0, 10);
      const patch: Partial<HistoryMeta> = {
        custom_title: editTitle.trim() || null,
        note: editNote.trim() || null,
        tags,
      };
      const updated = await workspaceRequest<RunItem>(`history/${item.id}`, {
        method: 'PATCH',
        data: patch,
      });
      setSavedItems(prev => prev ? resortSaved(prev.map(entry => entry.id === item.id ? updated : entry)) : prev);
      setEditingId(null);
    } catch (failure) {
      setHistoryError(failure instanceof Error ? failure.message : 'history_unavailable');
    } finally {
      setBusyId(null);
    }
  }

  async function deleteSaved(item: RunItem) {
    if (busyId || !window.confirm(copy.removeConfirm)) return;
    setBusyId(item.id);
    try {
      await workspaceRequest(`history/${item.id}`, {method: 'DELETE'});
      setSavedItems(prev => prev ? prev.filter(entry => entry.id !== item.id) : prev);
      setSelectedIds(prev => prev.filter(id => id !== item.id));
      if (editingId === item.id) setEditingId(null);
    } catch (failure) {
      setHistoryError(failure instanceof Error ? failure.message : 'history_unavailable');
    } finally {
      setBusyId(null);
    }
  }

  async function deleteTemporary(item: RunItem) {
    if (busyId || !window.confirm(copy.removeConfirm)) return;
    setBusyId(item.id);
    try {
      await workspaceRequest(`runs/${item.id}`, {method: 'DELETE'});
      setSessionItems(prev => prev.filter(entry => entry.id !== item.id));
    } catch (failure) {
      setProblem(failure instanceof Error ? failure.message : 'backend_unavailable');
    } finally {
      setBusyId(null);
    }
  }

  function toggleCompare(runId: string) {
    setSelectedIds(prev => {
      if (prev.includes(runId)) {
        const next = prev.filter(id => id !== runId);
        if (next.length < 2) setCompareOpen(false);
        return next;
      }
      if (prev.length >= 2) return prev;
      return [...prev, runId];
    });
  }

  const kindPills: {id: KindFilter; label: string}[] = [
    {id: 'all', label: hCopy.allTypes},
    {id: 'unified_360', label: hCopy.kind360},
    {id: 'compare_live', label: hCopy.kindCompare},
    {id: 'trends', label: hCopy.kindTrends},
    {id: 'wiki_pageviews', label: hCopy.kindWiki},
    {id: 'wiki_trends', label: hCopy.kindWikiTrends},
    {id: 'discourse', label: hCopy.kindDiscourse},
    {id: 'text_lab', label: hCopy.kindTextLab},
    {id: 'explore', label: hCopy.kindExplore},
  ];

  const hasFilters = Boolean(searchText.trim() || kindFilter !== 'all' || langFilter !== 'all' || pinnedOnly);

  return <>
    <header className="entry-title"><h1>{copy.listTitle}</h1><p>{copy.listBody}</p></header>
    <div className="product-actions">
      <Link className="entry-action" href="/research?preset=unified-360">{unified360Copy[language].badge}</Link>
      <Link className="product-secondary" href="/research">{copy.start}</Link>
    </div>

    {historyError && <p role="alert" className="study-error">{workspaceMessage(copy, historyError)}</p>}
    {savedPilot && <aside className="product-result-card entry-pilot-callout">
      <h2>{pilot.archiveTitle}</h2><p>{pilot.archiveBody}</p>
      <Link className="entry-link" href="/research/civil-pilot">{pilot.archiveAction}</Link>
    </aside>}

    {/* Top Filter Toolbar */}
    <section className="product-result-card history-toolbar" aria-label={hCopy.savedSection} data-testid="history-toolbar">
      <div className="history-toolbar-row">
        <input
          type="search"
          className="history-search-input"
          aria-label={hCopy.searchPlaceholder}
          placeholder={hCopy.searchPlaceholder}
          value={searchText}
          maxLength={120}
          onChange={event => setSearchText(event.target.value)}
        />
        <select
          className="history-lang-select"
          aria-label={hCopy.allLanguages}
          value={langFilter}
          onChange={event => setLangFilter(event.target.value as 'all' | 'tr' | 'en')}
        >
          <option value="all">{hCopy.allLanguages}</option>
          <option value="tr">TR</option>
          <option value="en">EN</option>
        </select>
        <button
          type="button"
          className={pinnedOnly ? 'entry-action history-pin-filter' : 'product-secondary history-pin-filter'}
          aria-pressed={pinnedOnly}
          onClick={() => setPinnedOnly(value => !value)}
        >
          <svg className="ui-inline-icon" width="13" height="13" viewBox="0 0 24 24" fill={pinnedOnly ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
          </svg>{' '}
          {hCopy.pinnedOnly}
        </button>
      </div>
      <div className="history-kind-pills" role="group" aria-label={hCopy.allTypes}>
        {kindPills.map(pill => (
          <button
            key={pill.id}
            type="button"
            className={kindFilter === pill.id ? 'history-pill is-active' : 'history-pill'}
            aria-pressed={kindFilter === pill.id}
            onClick={() => setKindFilter(pill.id)}
          >
            {pill.label}
          </button>
        ))}
      </div>
    </section>

    {/* Sticky Compare Bar when 2 saved runs are selected */}
    {selectedPair && (
      <div className="history-compare-bar" role="region" aria-label={hCopy.compareAction} data-testid="compare-action-bar">
        <span>{hCopy.selectedCount.replace('{count}', String(selectedIds.length))}</span>
        <div className="history-compare-bar-actions">
          <button
            type="button"
            className="entry-action"
            data-testid="compare-open-btn"
            onClick={() => {
              setCompareOpen(true);
              setTimeout(() => compareRef.current?.scrollIntoView({behavior: 'smooth', block: 'start'}), 50);
            }}
          >
            {hCopy.compareAction}
          </button>
          <button
            type="button"
            className="product-secondary"
            onClick={() => {setSelectedIds([]); setCompareOpen(false);}}
          >
            {hCopy.clearCompare}
          </button>
        </div>
      </div>
    )}

    <div ref={compareRef}>
      {compareOpen && selectedPair && (
        <HistoryComparePanel
          runs={selectedPair}
          sourceLabel={sourceLabel}
          onClose={() => setCompareOpen(false)}
        />
      )}
    </div>

    {problem ? <p className="study-error" role="alert">{workspaceMessage(copy, problem)}</p>
      : savedItems === null ? <p role="status">{copy.opening}</p>
      : (
        <>
          {savedItems.length > 0 && (
            <section className="history-section">
              <h2 className="history-section-title">{hCopy.savedSection} ({savedItems.length})</h2>
              <ul className="entry-source-list study-history">
                {savedItems.map(item => {
                  const isPinned = Boolean(item.meta?.pinned);
                  const isChecked = selectedIds.includes(item.id);
                  const disableCheck = !isChecked && selectedIds.length >= 2;
                  const isEditing = editingId === item.id;
                  const displayTitle = item.meta?.custom_title || (item.source === 'text'
                    ? textCopy[language].questions[item.term === 'topics' ? 'topics' : 'terms'] : item.term);
                  return (
                    <li className={`entry-source history-card ${isPinned ? 'is-pinned' : ''} ${isChecked ? 'is-selected' : ''}`} key={item.id}>
                      <div className="entry-source-copy">
                        <div className="history-card-top">
                          <p className="entry-meta">
                            {isPinned && (
                              <span className="history-pinned-pill">
                                <svg className="ui-inline-icon" width="11" height="11" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
                                  <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
                                </svg>{' '}
                                {hCopy.pinnedBadge}
                              </span>
                            )}
                            <span>{sourceLabel(item)}</span>
                            {item.language && <span> · {item.language.toUpperCase()}</span>}
                            <span> · {copy.states[item.status]}</span>
                          </p>
                          <label className="history-compare-check">
                            <input
                              type="checkbox"
                              checked={isChecked}
                              disabled={disableCheck}
                              onChange={() => toggleCompare(item.id)}
                            />
                            <span>{hCopy.compare}</span>
                          </label>
                        </div>
                        <h3>
                          <Link className="entry-link" href={'/results/' + item.id}>{displayTitle}</Link>
                        </h3>
                        <p className="history-card-meta-line">
                          {formatTimestamp(item.created_at, locale)} · {hCopy.saved}
                          {item.compare_summary?.date_start && (
                            <> · {item.compare_summary.date_start}{item.compare_summary.date_end && item.compare_summary.date_end !== item.compare_summary.date_start ? ` – ${item.compare_summary.date_end}` : ''}</>
                          )}
                          {item.compare_summary?.discourse_sample ? <> · N={item.compare_summary.discourse_sample}</> : null}
                        </p>
                        {item.meta?.tags?.length ? (
                          <ul className="theme-keyword-pills history-card-tags">
                            {item.meta.tags.map(tag => <li key={tag}>#{tag}</li>)}
                          </ul>
                        ) : null}
                        {item.meta?.note && <p className="history-card-note">{item.meta.note}</p>}

                        <div className="history-card-actions">
                          <button
                            type="button"
                            className="history-mini-btn"
                            disabled={busyId === item.id}
                            onClick={() => void togglePin(item)}
                          >
                            <svg className="ui-inline-icon" width="12" height="12" viewBox="0 0 24 24" fill={isPinned ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                              <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
                            </svg>{' '}
                            {isPinned ? hCopy.unpin : hCopy.pin}
                          </button>
                          <button
                            type="button"
                            className="history-mini-btn"
                            disabled={busyId === item.id}
                            onClick={() => isEditing ? setEditingId(null) : startEdit(item)}
                          >
                            {hCopy.editMeta}
                          </button>
                          <button
                            type="button"
                            className="history-mini-btn is-danger"
                            disabled={busyId === item.id}
                            onClick={() => void deleteSaved(item)}
                          >
                            {hCopy.delete}
                          </button>
                        </div>

                        {isEditing && (
                          <form
                            className="history-inline-editor"
                            onSubmit={event => {event.preventDefault(); void saveMeta(item);}}
                          >
                            <label>
                              {hCopy.customTitle}
                              <input
                                value={editTitle}
                                maxLength={160}
                                onChange={event => setEditTitle(event.target.value)}
                              />
                            </label>
                            <label>
                              {hCopy.noteLabel}
                              <textarea
                                rows={2}
                                value={editNote}
                                maxLength={1000}
                                onChange={event => setEditNote(event.target.value)}
                              />
                            </label>
                            <label>
                              {hCopy.tagsLabel}
                              <input
                                value={editTags}
                                maxLength={240}
                                placeholder="f1, gundem, tez"
                                onChange={event => setEditTags(event.target.value)}
                              />
                            </label>
                            <div className="history-card-actions">
                              <button type="submit" className="entry-action" disabled={busyId === item.id}>
                                {hCopy.saveMeta}
                              </button>
                              <button type="button" className="product-secondary" onClick={() => setEditingId(null)}>
                                {hCopy.cancel}
                              </button>
                            </div>
                          </form>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          {filteredSessionItems.length > 0 && (
            <section className="history-section">
              <h2 className="history-section-title">{hCopy.sessionSection} ({filteredSessionItems.length})</h2>
              <ul className="entry-source-list study-history">
                {filteredSessionItems.map(item => (
                  <li className="entry-source history-card" key={item.id}>
                    <div className="entry-source-copy">
                      <p className="entry-meta">{sourceLabel(item)} · {copy.states[item.status]}</p>
                      <h3>
                        <Link className="entry-link" href={'/results/' + item.id}>
                          {item.source === 'text'
                            ? textCopy[language].questions[item.term === 'topics' ? 'topics' : 'terms'] : item.term}
                        </Link>
                      </h3>
                      <p className="history-card-meta-line">{formatTimestamp(item.created_at, locale)} · {hCopy.temporary}</p>
                      <div className="history-card-actions">
                        <button
                          type="button"
                          className="history-mini-btn is-danger"
                          disabled={busyId === item.id}
                          onClick={() => void deleteTemporary(item)}
                        >
                          {hCopy.delete}
                        </button>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {savedItems.length === 0 && filteredSessionItems.length === 0 && (
            <p className="entry-note">{hasFilters ? hCopy.noMatches : copy.empty}</p>
          )}
        </>
      )}
  </>;
}

function ApiResult({run, copy, evidence}: {run: Run; copy: WorkspaceCopy; evidence: EvidencePackage[]}) {
  const locale = useLocale();
  if (run.result?.kind !== 'trends') return null;
  const {data, profile} = run.result;
  if ('series' in data) return null;
  const summary = data.summary;
  if (!summary) return <p role="alert" className="study-error">{copy.errors.invalid_response}</p>;
  const fictional = data.source === 'fictional_trends_research';
  const sourced = evidence.find(item => item.scope.source === 'google_trends' && item.scope.query === data.term &&
    item.scope.start_date === data.start_month && item.scope.end_date === data.end_month &&
    item.scope.geography === summary.geography && item.scope.requested_geography === data.requested_geography &&
    item.source_reference === 'https://trends.googleapis.com' && item.fictional === fictional);
  const fact = sourced?.facts.find(item => item.metric === 'search_summary' && item.kind === 'observed');
  if ((!fictional && data.source !== 'google_trends_research') || data.measurement !== 'consistently_scaled_search_interest' ||
      run.scope.source !== 'trends' || run.scope.term !== data.term || run.scope.start !== data.start_month ||
      run.scope.end !== data.end_month || run.scope.geography !== summary.geography || !fact ||
      !Object.entries(fact.values).every(([key, value]) => summary[key as keyof typeof summary] === value)) {
    return <p role="alert" className="study-error">{copy.errors.invalid_response}</p>;
  }
  const labels = {
    tr: {daily: 'Günlük', weekly: 'Haftalık', monthly: 'Aylık', yearly: 'Yıllık'},
    en: {daily: 'Daily', weekly: 'Weekly', monthly: 'Monthly', yearly: 'Yearly'},
  };
  const cadence = labels[locale === 'tr' ? 'tr' : 'en'][summary.cadence];
  const studyCopy = trendsStudyCopy[locale === 'tr' ? 'tr' : 'en'];
  const region = new Intl.DisplayNames(locale, {type: 'region'}).of(summary.geography);
  const direction = {increased: copy.up, decreased: copy.down, unchanged: copy.same, insufficient: copy.insufficient};
  const availability = copy.availability.replace('{observed}', String(summary.nonzero)).replace('{zeros}', String(summary.ambiguous_zero))
    .replace('{missing}', String(summary.missing)).replace('{suppressed}', String(summary.suppressed));
  return <ResearchResultLayout lead={{id: 'official-trends-result', question: copy.question.replace('{term}', () => data.term),
    answer: direction[summary.direction], badge: fictional ? studyCopy.fiction + ' · ' + copy.fixtureLabel : copy.apiLabel,
    scope: `${copy.scope} · ${region} · ${data.start_month} – ${data.end_month}`}}
    caution={<p>{copy.limits}</p>}
    next={<Link className="entry-link" href="/research?question=interest&mode=top_queries#trends-workbench">{studyCopy.modes.top_queries}</Link>}
    details={<><p>{copy.measurement}</p><p>{availability}</p><p>{profile} · {fact.id}</p>
      {!fictional && <a className="entry-link" href="https://developers.google.com/search/apis/trends">{studyCopy.official}</a>}
    </>}>
    {fictional && <p className="entry-note">{copy.fixtureHelp}</p>}
    <section className="product-result-card study-panel">
      <h2>{fictional ? studyCopy.fixturePeriods : copy.observed}</h2>
      <p>{formatDate(summary.first_period, locale)} – {formatDate(summary.last_period, locale)} · {cadence}</p>
      {summary.peak_period && <p>{copy.peak.replace('{date}', formatDate(summary.peak_period, locale))}</p>}
    </section>
  </ResearchResultLayout>;
}

export function ResearchRunPage({runId, copy}: {runId: string; copy: WorkspaceCopy}) {
  const locale = useLocale();
  const history = historyCopy[locale === 'tr' ? 'tr' : 'en'];
  const router = useRouter();
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [pending, setPending] = useState(false);
  const [permission, setPermission] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function check() {
      try {
        const value = await workspaceRequest<Run>('runs/' + runId, {method: 'GET', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)])});
        if (controller.signal.aborted) return;
        setRun(value);
        if (value.status === 'running') timer = setTimeout(check, 400);
      } catch (failure) {
        if (controller.signal.aborted) return;
        const code = failure instanceof Error ? failure.message : 'backend_unavailable';
        if (code === 'not_found') setRun(null);
        setError(code);
      }
    }
    void check();
    return () => {clearTimeout(timer); controller.abort();};
  }, [runId, reload]);

  const expiresAt = run?.expires_at;
  useEffect(() => {
    if (!expiresAt) return;
    let timer: ReturnType<typeof setTimeout>;
    const expiry = Date.parse(expiresAt);
    function schedule() {
      const remaining = expiry - Date.now();
      if (remaining > 0) {
        timer = setTimeout(schedule, Math.min(remaining, 2_147_483_647));
      } else {
        setRun(null);
        setError('not_found');
      }
    }
    schedule();
    return () => clearTimeout(timer);
  }, [expiresAt]);

  async function action(name: 'cancel' | 'delete' | 'copy' | 'save') {
    if (!run || pending) return;
    if (name === 'delete' && !window.confirm(copy.removeConfirm)) return;
    setPending(true); setError(null);
    try {
      if (name === 'cancel') {
        await workspaceRequest('runs/' + runId + '/cancel', {method: 'POST'});
        setReload(value => value + 1);
      } else if (name === 'delete') {
        await workspaceRequest('runs/' + runId, {method: 'DELETE'});
        router.push('/results');
      } else if (name === 'save') {
        setRun(await workspaceRequest<Run>('runs/' + runId + '/save', {method: 'POST', data: {permission}}));
      } else if (run.source === 'text_lab') {
        router.push('/research?preset=text');
      } else if (run.source === 'compare_live') {
        const params = new URLSearchParams({preset: 'compare'});
        if (run.scope.source === 'compare_live') {
          params.set('topicA', run.scope.topic_a);
          params.set('topicB', run.scope.topic_b);
          params.set('lang', run.scope.language);
          params.set('geo', run.scope.geo);
          if (run.scope.window !== 'custom') params.set('days', run.scope.window);
        }
        router.push('/research?' + params.toString());
      } else if (run.source === 'unified_360') {
        const params = new URLSearchParams({preset: 'unified-360'});
        if (run.scope.source === 'unified_360' && run.scope.topic) params.set('topic', run.scope.topic);
        router.push('/research?' + params.toString());
      } else {
        const draft = await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: run.source}});
        const explore = (value: ExploreDraft) => value.reference_kind === 'relative' || value.reference_kind === 'csv_only'
          ? value : {source: 'explore', url: value.url, sha256: value.sha256, question: value.question,
              geography_source: value.geography_source, reference_kind: value.reference_kind};
        const scope = run.scope.source === 'explore' ? explore(run.scope)
          : run.scope.source === 'wiki_explore' ? {...run.scope, explore: explore(run.scope.explore)} : run.scope;
        await workspaceRequest('drafts/' + draft.id, {method: 'PATCH', data: {scope, version: draft.version}});
        router.push('/research/' + draft.id);
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'backend_unavailable');
      if (name === 'cancel') setReload(value => value + 1);
    } finally {setPending(false);}
  }

  const evidence = (run?.evidence ?? []).map(projectEvidencePackage).filter((item): item is EvidencePackage => Boolean(item));
  const saveable = run?.status === 'completed' && !run.fictional
    && ['wiki_explore', 'explore', 'wiki_pageviews', 'trends', 'wiki_trends', 'discourse', 'text_lab', 'unified_360', 'compare_live'].includes(run.source);
  const simulation = run?.result?.kind === 'simulation' && run.scope.source === 'simulation' ? projectResearchResult(run.result.data) : null;
  const localSimulation = simulation?.scope.source === 'lemmy_fixture' && run?.scope.source === 'simulation'
    && simulation.scope.query === run.scope.term && simulation.scope.content === run.scope.content && simulation.scope.mode === run.scope.mode ? simulation : null;
  const simulationEvidence = localSimulation && evidence.find(item => item.fictional && item.scope.source === 'lemmy_fixture'
    && item.scope.query === localSimulation.scope.query && item.scope.content === localSimulation.scope.content
    && item.scope.mode === localSimulation.scope.mode && item.scope.geography === 'UNKNOWN'
    && item.scope.start_date === localSimulation.scope.start_date && item.scope.end_date === localSimulation.scope.end_date
    && item.facts.find(fact => fact.metric === 'sample')?.values.selected === localSimulation.records.length);

  const hideDefaultHeading = run?.result?.kind === 'wiki_explore'
    || run?.result?.kind === 'wiki_trends'
    || run?.result?.kind === 'discourse'
    || run?.result?.kind === 'text_lab'
    || run?.result?.kind === 'unified_360'
    || run?.result?.kind === 'compare_live';

  return <ResearchExportProvider>
    <Link className="entry-link entry-back no-print" href="/results">← {copy.backResults}</Link>
    <header className="entry-title result-page-title">
      {!hideDefaultHeading && <h1>{copy.requestTitle}</h1>}
      {run && <p className="no-print">{copy.expires.replace('{date}', formatTimestamp(run.expires_at, locale))}</p>}
    </header>
    {error && <p className="study-error" role="alert">{workspaceMessage(copy, error)}</p>}
    {run?.history_error && <p className="study-error" role="alert">{workspaceMessage(copy, run.history_error)}</p>}
    {!run && !error && <p role="status">{copy.opening}</p>}
    {run?.status === 'running' && <p role="status">{copy.progress}</p>}
    {run?.status === 'failed' && <p className="study-error" role="alert">{workspaceMessage(copy, run.code ?? 'invalid_response')}</p>}
    {run?.status === 'cancelled' && <p role="status">{copy.cancelled}</p>}
    {run?.status === 'completed' && run.result && <ExportToolbar run={run} />}
    {run?.result && <div className="study-run-content">
      {run.result.kind === 'explore' && run.scope.source === 'explore' &&
        <TrendsCsvResults data={{...run.result.data, source: 'google_trends_website_csv', measurement: 'request_relative_0_to_100'}}
          sha256={run.scope.sha256} runId={run.id} evidence={evidence} analysis={run.analysis}
          question={run.scope.question} geographySource={run.scope.geography_source} referenceKind={run.scope.reference_kind} />}
      {run.result.kind === 'trends' && run.scope.source === 'trends' && ('series' in run.result.data
        ? <LiveTrendsResultView key={run.id} runId={run.id} scope={run.scope} data={run.result.data} analysis={run.analysis} />
        : <ApiResult run={run} copy={copy} evidence={evidence} />)}
      {run.result.kind === 'trends_related' && run.scope.source === 'trends_related' &&
        <TrendsRelatedResult result={run.result.data} scope={run.scope} copy={copy} />}
      {run.result.kind === 'text' && run.scope.source === 'text' && <TextStudyResult scope={run.scope} result={run.result.data} />}
      {run.result.kind === 'wiki_pageviews' && run.scope.source === 'wiki_pageviews' &&
        <WikiPageviewsResult key={run.id} scope={run.scope} data={run.result.data}
          analysis={run.analysis} runId={run.id} saved={run.series_interpretation} />}
      {run.result.kind === 'wiki_comparison' && run.scope.source === 'wiki_pageviews' && run.analysis &&
        <WikiComparisonResult key={run.id} scope={run.scope} data={run.result.data}
          analysis={run.analysis} runId={run.id} saved={run.series_interpretation} />}
      {run.result.kind === 'wiki_explore' && run.scope.source === 'wiki_explore' &&
        <CrossStudyResult key={run.id} runId={run.id} scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'wiki_trends' && run.scope.source === 'wiki_trends' &&
        <WikiTrendsResultView key={run.id} runId={run.id} scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'discourse' && run.scope.source === 'discourse' &&
        <LiveDiscourseResultView key={run.id} runId={run.id} scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'text_lab' && run.scope.source === 'text_lab' &&
        <TextLabResultView key={run.id} runId={run.id} scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'unified_360' && run.scope.source === 'unified_360' &&
        <Unified360ResultView key={run.id} runId={run.id} scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'compare_live' && run.scope.source === 'compare_live' &&
        <LiveCompareResultView key={run.id} runId={run.id} scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'trends_simulation' && run.scope.source === 'trends_simulation' &&
        <TrendsStudyResultView scope={run.scope} data={run.result.data} />}
      {run.result.kind === 'simulation' && (localSimulation && simulationEvidence
        ? <div id="workspace-results"><DiscussionResearchResult result={localSimulation} interpretation={simulationEvidence.status === 'exploratory' &&
            <ResearchInterpretationAI evidence={simulationEvidence} runId={run.id} />} /></div>
        : <p className="study-error" role="alert">{workspaceMessage(copy, 'invalid_response')}</p>)}
    </div>}
    {saveable && <section className="product-result-card study-panel no-print" aria-label={history.save}>
      <p role="status">{run?.saved_at ? history.saved : history.temporary}</p>
      {!run?.saved_at && <>
        <label className="study-consent"><input type="checkbox" checked={permission} onChange={event => setPermission(event.target.checked)} />{history.consent}</label>
        <button type="button" className="entry-action" disabled={!permission || pending} onClick={() => void action('save')}>{history.save}</button>
      </>}
    </section>}
    <div className="product-actions no-print">
      {run?.status === 'running' ? <button type="button" className="product-secondary" disabled={pending} onClick={() => void action('cancel')}>{copy.cancel}</button>
        : run && <>
          <button type="button" className="entry-action" disabled={pending} onClick={() => void action('copy')}>{copy.copy}</button>
          <button type="button" className="product-secondary" disabled={pending} onClick={() => void action('delete')}>{copy.remove}</button>
        </>}
      {error && <button type="button" className="product-secondary" onClick={() => {setError(null); setReload(value => value + 1);}}>{copy.retry}</button>}
    </div>
  </ResearchExportProvider>;
}
