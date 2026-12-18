'use client';

import {useEffect, useMemo, useRef, useState, type FormEvent} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {QUICK_PICK_TOPICS} from '@/lib/case-gallery';
import {
  liveDiscourseCopy, validDiscourseQuery,
  type CollectiveDiscourseSummary, type DiscourseBriefResponse, type DiscourseFilteringFunnel, type DiscourseScope, type DiscourseSourceId, type HissiyatDimensionId, type LiveDiscourseResult,
} from '@/lib/live-discourse';
import {splitLabeledBullet} from '@/lib/monthly-pulse';
import type {NlpEngineOption} from '@/lib/nlp-telemetry';
import type {JourneyScope} from '@/lib/research-journey-scope';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Draft, type Run} from '@/lib/research-workspace';
import {useRegisterDiscourseBrief} from './export-toolbar';
import {ExcerptTranslateControl, useExcerptTranslation} from './excerpt-translator';
import {NlpEngineSelector, NlpTelemetryBadge} from './nlp-telemetry';
import {ResearchResultLayout, ResultMetrics} from './research-result-layout';

const publicSources: DiscourseSourceId[] = ['bluesky', 'mastodon', 'lemmy', 'hackernews'];
const allSources: DiscourseSourceId[] = [...publicSources, 'wikimedia_talk'];
const dimensionOrder: HissiyatDimensionId[] = ['experience', 'need_question', 'concern_critique', 'positive_support'];

function fill(template: string, values: Record<string, string>) {
  return template.replace(/\{([a-z]+)\}/g, (match, key: string) => values[key] ?? match);
}

export function CollectiveDiscourseCard({
  summary,
  compact = false,
  testId = 'collective-discourse-summary',
}: {
  summary?: CollectiveDiscourseSummary | null;
  compact?: boolean;
  testId?: string;
}) {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = liveDiscourseCopy[uiLocale];
  if (!summary || (!summary.summary && !summary.headline)) return null;

  return (
    <div
      className={compact ? 'pulse-collective-card is-compact' : 'pulse-collective-card'}
      data-testid={testId}
    >
      <div className="pulse-collective-head">
        <strong className="pulse-icon-label">
          <svg className="ui-inline-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          </svg>{' '}
          {copy.collectiveHeading}
        </strong>
        {summary.ai_status === 'verified' && summary.model_used && (
          <span className="pulse-ai-chip">{summary.model_used}</span>
        )}
      </div>
      {summary.headline && <h3 className="pulse-collective-headline">{summary.headline}</h3>}
      {summary.summary && <p className="pulse-collective-summary">{summary.summary}</p>}
      {summary.key_tensions.length > 0 && (
        <ul className="pulse-collective-tensions">
          {summary.key_tensions.map((item, idx) => {
            const part = splitLabeledBullet(item);
            return (
              <li key={idx}>
                {part.label ? (
                  <>
                    <strong className="brief-bullet-label">{part.label}:</strong> {part.body}
                  </>
                ) : (
                  part.body
                )}
              </li>
            );
          })}
        </ul>
      )}
      {summary.caveat && <p className="pulse-caveat-note">{summary.caveat}</p>}
    </div>
  );
}

export function DiscourseFunnelBanner({
  funnel,
  lowHumanSample,
  hiddenProfane,
}: {
  funnel?: DiscourseFilteringFunnel;
  lowHumanSample?: boolean;
  hiddenProfane?: number;
}) {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const dCopy = liveDiscourseCopy[uiLocale];
  const fCopy = dCopy.funnel;
  const number = new Intl.NumberFormat(uiLocale, {maximumFractionDigits: 0});

  if (!funnel || funnel.raw_fetched <= 0) return null;
  const detNews = funnel.excluded_news_bots ?? 0;
  const neuralNews = funnel.excluded_neural_news ?? 0;
  const totalNews = detNews + neuralNews;
  const irrel = funnel.excluded_irrelevant ?? 0;
  const human = funnel.human_sample_n ?? 0;
  const profaneCount = hiddenProfane ?? funnel.hidden_low_quality_or_profane ?? 0;
  const showLowNotice = Boolean(lowHumanSample || (human < 5 && totalNews > 0));
  const newsTooltip = neuralNews > 0
    ? fill(fCopy.neuralDetail, {det: number.format(detNews), neural: number.format(neuralNews)})
    : undefined;

  return (
    <div className="discourse-funnel-wrap" data-testid="discourse-funnel-strip">
      <div className="discourse-funnel-strip" role="region" aria-label={fCopy.title}>
        <span className="funnel-strip-title">{fCopy.title}</span>
        <div className="funnel-stat-chips">
          <span className="funnel-stat-chip">
            {fill(fCopy.scanned, {count: number.format(funnel.raw_fetched)})}
          </span>
          {totalNews > 0 && (
            <span className="funnel-stat-chip is-filtered" title={newsTooltip}>
              − {fill(fCopy.newsFiltered, {count: number.format(totalNews)})}
            </span>
          )}
          {irrel > 0 && (
            <span className="funnel-stat-chip is-muted">
              − {fill(fCopy.irrelevantFiltered, {count: number.format(irrel)})}
            </span>
          )}
          {profaneCount > 0 && (
            <span className="funnel-stat-chip is-muted">
              − {fill(dCopy.hiddenProfaneNote, {count: number.format(profaneCount)})}
            </span>
          )}
          <span className="funnel-stat-chip is-human">
            → {fill(fCopy.humanKept, {count: number.format(human)})}
          </span>
        </div>
      </div>
      {showLowNotice && (
        <aside className="low-human-notice" role="status" data-testid="low-human-sample-notice">
          <strong>{fCopy.lowSampleTitle}</strong>
          <p>{fill(fCopy.lowSampleBody, {news: number.format(totalNews), human: number.format(human)})}</p>
        </aside>
      )}
    </div>
  );
}

export type DiscoursePrefill = {
  topic?: string;
  lang?: 'tr' | 'en';
  wiki?: string;
};

export function LiveDiscourseForm({
  initial,
  journey,
  active = true,
  prefill,
}: {
  initial?: Draft;
  journey?: JourneyScope;
  active?: boolean;
  prefill?: DiscoursePrefill;
}) {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = liveDiscourseCopy[uiLocale];
  const router = useRouter();
  const saved = initial?.scope?.source === 'discourse' ? initial.scope : null;

  const [draft, setDraft] = useState(initial);
  const [localQuestion, setLocalQuestion] = useState(saved?.question ?? '');
  const [query, setQuery] = useState(saved?.query ?? prefill?.topic ?? '');
  const [language, setLanguage] = useState<'tr' | 'en'>(saved?.language ?? prefill?.lang ?? uiLocale);
  // Keep Wikipedia Editorial Talk opt-in by default so wiki meta-chatter never pollutes public opinion uninvited.
  const [sources, setSources] = useState<DiscourseSourceId[]>(
    saved?.sources ?? ['bluesky', 'mastodon', 'lemmy', 'hackernews'],
  );
  const [wikiTitle, setWikiTitle] = useState(saved?.wiki_title ?? prefill?.wiki ?? '');
  const [nlpEngine, setNlpEngine] = useState<NlpEngineOption>(saved?.nlp_engine ?? 'auto');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const running = useRef<AbortController | null>(null);

  const question = (journey?.question ?? localQuestion).trim();
  useEffect(() => () => running.current?.abort(), [active]);

  function toggleSource(id: DiscourseSourceId) {
    setError('');
    setSources(current => current.includes(id) ? current.filter(item => item !== id) : [...current, id]);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (running.current || !active) return;
    const cleaned = query.normalize('NFC').replace(/\s+/g, ' ').trim();
    if (!validDiscourseQuery(cleaned)) {
      setError('invalid_query');
      return;
    }
    if (sources.length === 0) {
      setError('no_sources');
      return;
    }
    setError('');
    const controller = new AbortController();
    running.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(62000)]);
    setBusy(true);
    try {
      const cleanedWiki = wikiTitle.normalize('NFC').replace(/\s+/g, ' ').trim();
      const scope: DiscourseScope = {
        source: 'discourse',
        query: cleaned,
        language,
        ui_locale: uiLocale,
        sources: allSources.filter(src => sources.includes(src)),
        nlp_engine: nlpEngine,
        ...(sources.includes('wikimedia_talk') && cleanedWiki ? {wiki_title: cleanedWiki} : {}),
        ...(question ? {question} : {}),
      };
      const current = draft?.source === 'discourse'
        ? draft
        : await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'discourse'}, signal});
      if (controller.signal.aborted) return;
      const updated = await workspaceRequest<Draft>('drafts/' + current.id, {
        method: 'PATCH', data: {version: current.version, scope}, signal,
      });
      if (controller.signal.aborted) return;
      setDraft(updated);
      const run = await workspaceRequest<Run>('runs', {
        method: 'POST', data: {draft_id: updated.id, version: updated.version, permission: true}, signal,
      });
      if (!controller.signal.aborted) {
        router.push('/results/' + run.id);
        journey?.finishQuestion?.();
      }
    } catch (failure) {
      if (controller.signal.aborted) return;
      const code = failure instanceof WorkspaceError ? failure.message : 'backend_unavailable';
      if (code === 'not_found' || code === 'draft_changed') setDraft(undefined);
      setError(code);
    } finally {
      running.current = null;
      setBusy(false);
    }
  }

  return (
    <section id="live-discourse-form" aria-labelledby="live-discourse-heading">
      <header className="entry-title">
        {journey ? <h2 id="live-discourse-heading">{copy.title}</h2> : <h1 id="live-discourse-heading">{copy.title}</h1>}
        <p>{copy.intro}</p>
      </header>
      <form className="study-form" noValidate onSubmit={submit}>
        <fieldset disabled={busy}>
          {!journey && (
            <label htmlFor="discourse-question">
              {copy.questionLabel}
              <input id="discourse-question" maxLength={240} value={localQuestion}
                onChange={event => setLocalQuestion(event.target.value)} />
            </label>
          )}
          <label htmlFor="discourse-topic">{copy.topicLabel}</label>
          <input
            id="discourse-topic"
            required
            maxLength={120}
            placeholder={copy.topicPlaceholder}
            value={query}
            onChange={event => {setQuery(event.target.value); setError('');}}
          />
          <div className="quick-pick-row" role="group" aria-label={uiLocale === 'tr' ? 'Hızlı konu seçimi' : 'Quick-pick topics'}>
            {QUICK_PICK_TOPICS[language].map(chip => (
              <button
                key={chip}
                type="button"
                className={query === chip ? 'quick-pick-chip is-active' : 'quick-pick-chip'}
                onClick={() => {setQuery(chip); setError('');}}
              >
                {chip}
              </button>
            ))}
          </div>

          <label htmlFor="discourse-language">{copy.languageLabel}</label>
          <select id="discourse-language" value={language} onChange={event => setLanguage(event.target.value as 'tr' | 'en')}>
            <option value="tr">{copy.languages.tr}</option>
            <option value="en">{copy.languages.en}</option>
          </select>

          <fieldset className="discourse-source-checks">
            <legend>{copy.sourcesLabel}</legend>
            {publicSources.map(id => (
              <label key={id} className="study-consent discourse-source-option">
                <input
                  type="checkbox"
                  checked={sources.includes(id)}
                  onChange={() => toggleSource(id)}
                />
                <span>
                  <strong>{copy.sources[id].label}</strong>
                  <small>{copy.sources[id].note}</small>
                </span>
              </label>
            ))}
          </fieldset>

          <fieldset className="discourse-source-checks is-editorial">
            <legend>{copy.editorialGroupLabel}</legend>
            <label className="study-consent discourse-source-option">
              <input
                type="checkbox"
                checked={sources.includes('wikimedia_talk')}
                onChange={() => toggleSource('wikimedia_talk')}
              />
              <span>
                <strong>{copy.sources.wikimedia_talk.label}</strong>
                <small>{copy.editorialGroupHint}</small>
              </span>
            </label>
            {sources.includes('wikimedia_talk') && (
              <div>
                <label htmlFor="discourse-wiki-title">{copy.wikiTitleLabel}</label>
                <input
                  id="discourse-wiki-title"
                  maxLength={200}
                  value={wikiTitle}
                  onChange={event => setWikiTitle(event.target.value)}
                />
                <p className="result-chart-note">{copy.wikiTitleHelp}</p>
              </div>
            )}
          </fieldset>

          <NlpEngineSelector
            id="discourse-nlp-engine"
            value={nlpEngine}
            onChange={setNlpEngine}
            disabled={busy}
          />

          <p className="entry-boundary">{copy.privacyNotice}</p>
          <button id="discourse-submit" className="entry-action" type="submit">{copy.run}</button>
        </fieldset>
        {busy && <p role="status">{copy.running}</p>}
        {error && (
          <p className="study-error" role="alert">
            {Object.hasOwn(copy.errors, error)
              ? copy.errors[error as keyof typeof copy.errors]
              : workspaceMessage(workspaceCopy[uiLocale], error)}
          </p>
        )}
      </form>
    </section>
  );
}

export function LiveDiscourseResultView({
  runId,
  scope,
  data,
}: {
  runId: string;
  scope: DiscourseScope;
  data: LiveDiscourseResult;
}) {
  const uiLocale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = liveDiscourseCopy[uiLocale];
  const registerDiscourseBrief = useRegisterDiscourseBrief();
  const number = new Intl.NumberFormat(uiLocale, {maximumFractionDigits: 1});
  const dateFmt = new Intl.DateTimeFormat(uiLocale, {dateStyle: 'medium', timeStyle: 'short'});

  const [brief, setBrief] = useState<DiscourseBriefResponse | null>(null);
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefError, setBriefError] = useState<string | null>(null);
  const activeReq = useRef<AbortController | null>(null);
  const discourseExcerptTexts = useMemo(() => data.excerpts.map(item => item.excerpt), [data.excerpts]);
  const excerptTranslation = useExcerptTranslation({
    texts: discourseExcerptTexts,
    uiLocale,
    declaredLang: data.language,
  });

  useEffect(() => () => activeReq.current?.abort(), [runId]);

  async function requestBrief() {
    if (briefLoading) return;
    activeReq.current?.abort();
    const controller = new AbortController();
    activeReq.current = controller;
    setBriefLoading(true);
    setBriefError(null);
    try {
      const response = await workspaceRequest<DiscourseBriefResponse>(`runs/${runId}/discourse-brief`, {
        method: 'POST',
        data: {language: uiLocale},
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(52000)]),
      });
      if (!controller.signal.aborted) {
        setBrief(response);
        registerDiscourseBrief?.(response);
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setBriefError(failure instanceof WorkspaceError ? failure.message : 'gemini_unavailable');
      }
    } finally {
      if (!controller.signal.aborted) setBriefLoading(false);
    }
  }

  const question = scope.question || fill(copy.defaultQuestion, {topic: data.query});
  const answer = data.sample_size > 0
    ? fill(copy.sampleHeadline, {count: number.format(data.sample_size)})
    : fill(copy.emptyHeadline, {topic: data.query});
  const activeSourceNames = data.sources_active.map(id => copy.sourceNames[id] ?? id).join(', ');
  const scopeSubtitle = `${copy.languages[data.language]} · ${activeSourceNames || (copy.sourceNames[data.sources_requested[0]] ?? '')} · ${dateFmt.format(new Date(data.collected_at))}`;

  const dimensionsById = new Map(data.hissiyat_profile.dimensions.map(d => [d.id, d]));
  const neutralCount = data.hissiyat_profile.neutral_informational_count ?? data.hissiyat_profile.unclassified_count;
  const neutralPct = data.hissiyat_profile.neutral_informational_percent
    ?? (data.hissiyat_profile.total_analyzed > 0 ? Math.round((neutralCount / data.hissiyat_profile.total_analyzed) * 1000) / 10 : 0);
  const editorialExcerpts = data.editorial_excerpts ?? [];

  return (
    <ResearchResultLayout
      className="measured-result"
      lead={{
        id: 'live-discourse-result',
        questionAsHeading: true,
        badge: copy.badge,
        question,
        answer,
        scope: scopeSubtitle,
      }}
      measurementNote={<p>{data.caveat}</p>}
      next={<><p>{copy.nextPrompt}</p><Link className="entry-link" href="/research?preset=discourse">{copy.nextLink}</Link></>}
      details={
        <>
          <h3>{copy.sourceBreakdownTitle}</h3>
          <ul className="discourse-status-list">
            {data.sources_requested.map(src => {
              const info = data.source_status[src];
              const statusKey = (info?.status ?? 'empty') as keyof typeof copy.statusLabels;
              const statusLabel = copy.statusLabels[statusKey] ?? info?.status ?? '';
              return (
                <li key={src}>
                  <strong>{copy.sourceNames[src] ?? src}</strong>: {number.format(data.source_counts[src] ?? 0)} · {statusLabel}
                  {info?.error ? ` (${info.error})` : ''}
                </li>
              );
            })}
          </ul>
          {data.talk_page?.page_url && (
            <p>
              <a className="entry-link" href={data.talk_page.page_url} target="_blank" rel="noreferrer">
                {copy.talkPageLink}{data.talk_page.talk_title ? ` (${data.talk_page.talk_title})` : ''}
              </a>
            </p>
          )}
          <p>{copy.privacyNotice}</p>
        </>
      }
    >
      <ResultMetrics items={[
        {
          label: copy.metrics.sample,
          value: number.format(data.sample_size),
          note: activeSourceNames || '—',
        },
        ...data.sources_requested.map(src => ({
          label: copy.sourceNames[src] ?? src,
          value: number.format(data.source_counts[src] ?? 0),
          note: copy.statusLabels[(data.source_status[src]?.status ?? 'empty') as keyof typeof copy.statusLabels] ?? '',
        })),
        {
          label: copy.metrics.themes,
          value: number.format(data.themes.length),
          note: copy.languages[data.language],
        },
      ]} />

      <DiscourseFunnelBanner
        funnel={data.filtering_funnel}
        lowHumanSample={data.low_human_sample}
        hiddenProfane={data.hidden_low_quality_or_profane}
      />

      {data.sample_size === 0 ? (
        <section className="product-result-card study-panel">
          <p>{copy.emptyBody}</p>
        </section>
      ) : (
        <>
          <CollectiveDiscourseCard summary={data.collective_summary} />

          <section className="product-result-card hissiyat-profile-card" aria-labelledby="hissiyat-profile-heading">
            <header className="hissiyat-card-head">
              <h2 id="hissiyat-profile-heading">{copy.profileTitle}</h2>
              <p className="result-chart-note">{copy.profileNote}</p>
              <NlpTelemetryBadge telemetry={data.nlp_telemetry} />
            </header>
            <ul className="hissiyat-bars">
              {dimensionOrder.map(dimId => {
                const dim = dimensionsById.get(dimId) ?? {id: dimId, count: 0, share_percent: 0};
                const meta = copy.dimensions[dimId];
                const barWidth = dim.count > 0 ? Math.max(4, Math.min(100, dim.share_percent)) : 0;
                return (
                  <li key={dimId} className={`hissiyat-bar-row is-${dimId}`}>
                    <div className="hissiyat-bar-label">
                      <strong>{meta.label}</strong>
                      <span className="hissiyat-bar-stat">
                        {number.format(dim.count)} / {number.format(data.hissiyat_profile.total_analyzed)} ({number.format(dim.share_percent)}%)
                      </span>
                    </div>
                    <div className="hissiyat-bar-track" aria-hidden="true">
                      <span className={`hissiyat-bar-fill is-${dimId}`} style={{width: `${barWidth}%`}} />
                    </div>
                    <p className="hissiyat-bar-note">{meta.note}</p>
                  </li>
                );
              })}
              {neutralCount > 0 && (
                <li className="hissiyat-bar-row is-neutral">
                  <div className="hissiyat-bar-label">
                    <strong>{copy.neutralLabel}</strong>
                    <span className="hissiyat-bar-stat">
                      {number.format(neutralCount)} / {number.format(data.hissiyat_profile.total_analyzed)} ({number.format(neutralPct)}%)
                    </span>
                  </div>
                  <div className="hissiyat-bar-track" aria-hidden="true">
                    <span className="hissiyat-bar-fill" style={{width: `${Math.max(4, Math.min(100, neutralPct))}%`}} />
                  </div>
                  <p className="hissiyat-bar-note">{copy.neutralNote}</p>
                </li>
              )}
            </ul>
          </section>

          <section className="product-result-card hissiyat-themes-card" aria-labelledby="hissiyat-themes-heading">
            <h2 id="hissiyat-themes-heading">{copy.themesTitle}</h2>
            {data.themes.length === 0 ? (
              <p className="result-chart-note">{copy.themesEmpty}</p>
            ) : (
              <div className="theme-cards">
                {data.themes.map(theme => (
                  <article key={theme.id} className="theme-card">
                    <div className="theme-card-head">
                      <h3>{theme.label}</h3>
                      <span className="theme-card-size">
                        {fill(copy.postCount, {count: number.format(theme.size)})} · {number.format(theme.share_percent)}%
                      </span>
                    </div>
                    {theme.keywords.length > 0 && (
                      <ul className="theme-keyword-pills">
                        {theme.keywords.map(word => <li key={word}>{word}</li>)}
                      </ul>
                    )}
                  </article>
                ))}
              </div>
            )}
            {data.top_keywords.length > 0 && (
              <div className="top-keywords-strip">
                <p className="event-analyst-section-label">{copy.keywordsTitle}</p>
                <ul className="theme-keyword-pills">
                  {data.top_keywords.map(item => (
                    <li key={item.term}>
                      {item.term} <span className="kw-count">({item.doc_count})</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>

          <section className="product-result-card event-analyst" aria-labelledby="discourse-ai-heading">
            <div className="event-analyst-header">
              <div>
                <h3 id="discourse-ai-heading">{copy.aiTitle}</h3>
                <p className="event-analyst-subtitle">{copy.aiSubtitle}</p>
              </div>
              {brief?.model_used && (
                <span className="event-analyst-model-badge">
                  {brief.model_used}
                  {brief.timing_ms ? ` · ${(brief.timing_ms.total_ms / 1000).toFixed(1)}s` : ''}
                </span>
              )}
            </div>

            <div className="event-analyst-actions">
              <button
                type="button"
                className="entry-action"
                disabled={briefLoading || data.sample_size < 2}
                onClick={() => void requestBrief()}
              >
                {brief?.ai_status === 'provider_error' ? copy.aiRetry : copy.aiButton}
              </button>
              {data.sample_size < 2 && <span className="result-chart-note">{copy.aiInsufficient}</span>}
            </div>

            {briefLoading && (
              <p className="event-analyst-status" role="status">
                <span className="event-analyst-pulse" aria-hidden="true" />
                {copy.aiRunning}
              </p>
            )}

            {briefError && (
              <div className="event-analyst-error-notice" role="alert">
                <p>{workspaceMessage(workspaceCopy[uiLocale], briefError)}</p>
              </div>
            )}

            {brief?.ai_status === 'key_missing' && (
              <aside className="entry-note" role="status">
                <p>{copy.aiKeyMissing}</p>
              </aside>
            )}

            {brief?.ai_status === 'provider_error' && (
              <div className="event-analyst-error-notice" role="alert">
                <p>{workspaceMessage(workspaceCopy[uiLocale], brief.ai_error?.code ?? 'gemini_unavailable')}</p>
                {brief.ai_error && (
                  <p className="event-analyst-error-meta">
                    {brief.ai_error.http_status ? `HTTP ${brief.ai_error.http_status} · ` : ''}
                    {brief.ai_error.code}
                    {brief.ai_error.model ? ` · model: ${brief.ai_error.model}` : ''}
                  </p>
                )}
                {brief.ai_error?.detail && (
                  <p className="event-analyst-error-detail">{brief.ai_error.detail}</p>
                )}
              </div>
            )}

            {brief?.ai_status === 'verified' && brief.brief && (
              <div className="event-analyst-output" data-testid="discourse-ai-brief">
                <h4 className="discourse-brief-headline">{brief.brief.headline}</h4>
                <p>{brief.brief.summary}</p>
                {brief.brief.dominant_themes.length > 0 && (
                  <div>
                    <p className="event-analyst-section-label">{copy.aiDominantThemes}</p>
                    <ul className="discourse-brief-themes">
                      {brief.brief.dominant_themes.map((item, idx) => {
                        const part = splitLabeledBullet(item);
                        return (
                          <li key={idx}>
                            {part.label ? (
                              <>
                                <strong className="brief-bullet-label">{part.label}:</strong> {part.body}
                              </>
                            ) : (
                              part.body
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}
                <p className="result-chart-note">{brief.brief.caveat}</p>
              </div>
            )}
          </section>

          <section className="product-result-card discourse-excerpts-card">
            {data.excerpts_stripped_on_save ? (
              <div className="entry-note">
                <strong>{copy.excerptsStrippedTitle}</strong>
                <p>{copy.excerptsStrippedBody}</p>
              </div>
            ) : (
              <>
                <details className="product-disclosure">
                  <summary>{fill(copy.excerptsTitle, {count: number.format(data.excerpts.length)})}</summary>
                  <div className="excerpt-section-bar">
                    <p className="result-chart-note">{copy.excerptsPrivacy}</p>
                    <ExcerptTranslateControl state={excerptTranslation} uiLocale={uiLocale} />
                  </div>
                  {data.sparse_curated_voices && (
                    <p className="entry-note">{copy.sparseVoicesNote}</p>
                  )}
                  <ul className="discourse-excerpt-list">
                    {data.excerpts.map((item, idx) => {
                      const shown = excerptTranslation.getText(idx, item.excerpt);
                      return (
                        <li key={item.id}>
                          <div className="evidence-item-meta">
                            <span className="evidence-type-tag">{copy.sourceNames[item.source] ?? item.source}</span>
                            <time dateTime={item.published_at}>{dateFmt.format(new Date(item.published_at))}</time>
                            {item.dimensions.map(dim => (
                              <span key={dim} className={`discourse-dim-pill is-${dim}`}>
                                {copy.dimensions[dim].label}
                              </span>
                            ))}
                            {shown.isTranslated && (
                              <span className="excerpt-translated-tag">{excerptTranslation.translatedTag}</span>
                            )}
                          </div>
                          <p className="discourse-excerpt-body">{shown.text}</p>
                        </li>
                      );
                    })}
                  </ul>
                </details>

                {data.editorial_separated && editorialExcerpts.length > 0 && (
                  <details className="product-disclosure editorial-disclosure">
                    <summary>{fill(copy.editorialExcerptsTitle, {count: number.format(editorialExcerpts.length)})}</summary>
                    <p className="result-chart-note">{copy.editorialSeparatedNote}</p>
                    <ul className="discourse-excerpt-list">
                      {editorialExcerpts.map(item => (
                        <li key={item.id}>
                          <div className="evidence-item-meta">
                            <span className="evidence-type-tag">{copy.sourceNames.wikimedia_talk}</span>
                            <time dateTime={item.published_at}>{dateFmt.format(new Date(item.published_at))}</time>
                          </div>
                          <p className="discourse-excerpt-body">{item.excerpt}</p>
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </>
            )}
          </section>
        </>
      )}
    </ResearchResultLayout>
  );
}
