'use client';

import {useEffect, useState} from 'react';
import {useLocale} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {TextStudyForm} from './text-study';
import {TrendsWorkbench} from './trends-workbench';
import {WikiPageviewsForm} from './wiki-pageviews';
import {CrossStudyForm} from './cross-study';
import {ExploreStudyForm} from './explore-study-form';
import {LiveDiscourseForm} from './live-discourse';
import {LiveTrendsForm, WikiTrendsForm} from './trends-live';
import {Unified360Form} from './unified-360';
import {
  WorkspaceError, workspaceMessage, workspaceRequest,
  type Draft, type Run, type SimulationDraft, type WorkspaceCopy, type WorkspaceSource,
} from '@/lib/research-workspace';

export function ResearchWorkspaceForm({source, draftId, copy, preparedCivil = false}: {
  source?: WorkspaceSource; draftId?: string; copy: WorkspaceCopy; preparedCivil?: boolean;
}) {
  const locale = useLocale();
  const router = useRouter();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [term, setTerm] = useState(source === 'simulation' ? 'community services' : '');
  const [content, setContent] = useState<SimulationDraft['content']>('mixed');
  const [mode, setMode] = useState<SimulationDraft['mode']>('topic');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!draftId) return;
    const controller = new AbortController();
    workspaceRequest<Draft>('drafts/' + draftId, {method: 'GET', signal: controller.signal}).then(value => {
      if (controller.signal.aborted) return;
      setDraft(value);
      if (value.scope?.source === 'simulation') {
        setTerm(value.scope.term); setContent(value.scope.content); setMode(value.scope.mode);
      }
    }).catch(failure => {if (!controller.signal.aborted) setError(failure.message);});
    return () => controller.abort();
  }, [draftId]);
  const selected = draft?.source ?? source;
  if (!selected) return <p role={error ? 'alert' : 'status'}>{error ? workspaceMessage(copy, error) : copy.opening}</p>;
  if (selected === 'text') return <TextStudyForm key={draft?.id} initial={draft ?? undefined} preparedCivil={preparedCivil} />;
  if (selected === 'wiki_pageviews') return <WikiPageviewsForm key={draft?.id} initial={draft ?? undefined} />;
  if (selected === 'wiki_explore') return <CrossStudyForm key={draft?.id} initial={draft ?? undefined} />;
  if (selected === 'wiki_trends') return <WikiTrendsForm key={draft?.id} initial={draft ?? undefined} />;
  if (selected === 'trends') return <LiveTrendsForm key={draft?.id} initial={draft ?? undefined} />;
  if (selected === 'discourse') return <LiveDiscourseForm key={draft?.id} initial={draft ?? undefined} />;
  if (selected === 'unified_360') return <Unified360Form key={draft?.id} initial={draft ?? undefined} />;
  if (selected === 'explore') return <ExploreStudyForm key={draft?.id} initial={draft ?? undefined} />;
  if (selected === 'trends_simulation' || selected === 'trends_related') {
    return <TrendsWorkbench key={draft?.id} local initial={draft ?? undefined} expanded />;
  }

  function markChanged() {
    setError(null);
  }
  async function submit(execute: boolean) {
    if (saving) return;
    setError(null);
    setSaving(true);
    try {
      const scope = {source: 'simulation' as const, term, content, mode};
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'simulation'}});
      setDraft(current);
      if (!draftId) window.history.replaceState(null, '', `/${locale}/research/${current.id}`);
      const updated = await workspaceRequest<Draft>('drafts/' + current.id, {
        method: 'PATCH', data: {version: current.version, scope},
      });
      setDraft(updated);
      if (updated.scope?.source === 'simulation') setTerm(updated.scope.term);
      if (!execute) return;
      const result = await workspaceRequest<Run>('runs', {method: 'POST', data: {
        draft_id: updated.id, version: updated.version, permission: true,
      }});
      router.push('/results/' + result.id);
    } catch (failure) {
      setError(failure instanceof WorkspaceError ? failure.message : 'invalid_input');
    } finally {
      setSaving(false);
    }
  }

  return <section id="topic-research" aria-labelledby="workspace-heading">
    {draftId && <Link className="entry-link entry-back" href="/lab?preset=community">← {copy.simulation.title}</Link>}
    <header className="entry-title"><h1 id="workspace-heading">{copy.simulation.title}</h1>
      <p>{copy.simulation.intro}</p>
    </header>
    <form className="study-form" onSubmit={event => {event.preventDefault(); void submit(true);}}>
      <fieldset disabled={saving}>
        <label htmlFor="simulation-example">{copy.simulation.examples}</label>
        <select id="simulation-example" value={term === 'community services' ? (content === 'posts' ? 'posts' : content === 'mixed' ? 'mixed' : 'custom') : term === 'public gardens' && content === 'mixed' ? 'empty' : 'custom'}
          onChange={event => {
            const example = event.target.value;
            if (example === 'custom') return;
            setTerm(example === 'empty' ? 'public gardens' : 'community services');
            setContent(example === 'posts' ? 'posts' : 'mixed'); markChanged();
          }}>
          {(['mixed', 'posts', 'empty', 'custom'] as const).map(example => <option key={example} value={example} disabled={example === 'custom'}>{copy.simulation[example]}</option>)}
        </select>
        <label htmlFor="study-term">{copy.simulation.filter}</label>
        <input id="study-term" required minLength={2} maxLength={120} value={term} onChange={event => {setTerm(event.target.value); markChanged();}} />
        <div className="study-months">
          <label>{copy.simulation.content}<select id="simulation-content" value={content} onChange={event => {setContent(event.target.value as SimulationDraft['content']); markChanged();}}>
            {(['mixed', 'posts', 'comments'] as const).map(value => <option key={value} value={value}>{copy.simulation.contentLabels[value]}</option>)}
          </select></label>
          <label>{copy.simulation.mode}<select id="simulation-mode" value={mode} onChange={event => {setMode(event.target.value as SimulationDraft['mode']); markChanged();}}>
            <option value="topic">{copy.simulation.topic}</option><option value="event">{copy.simulation.event}</option>
          </select></label>
        </div>
        <div className="product-actions">
          <button className="entry-action" type="submit">{copy.run}</button>
          <button className="product-secondary" type="button" onClick={() => void submit(false)}>{copy.review}</button>
        </div>
      </fieldset>
      {saving && <p role="status">{copy.save}</p>}
      {!saving && draft?.scope && !error && <p role="status">{copy.saved}</p>}
      {error && <p className="study-error" role="alert">{error === 'invalid_input' ? copy.simulation.invalidScope : workspaceMessage(copy, error)}</p>}
    </form>
  </section>;
}
