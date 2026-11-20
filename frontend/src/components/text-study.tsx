'use client';

import {useEffect, useState} from 'react';
import {useLocale, useTranslations} from 'next-intl';
import {Link, useRouter} from '@/i18n/navigation';
import {ResearchResultLayout} from './research-result-layout';
import {workspaceRequest, type Draft, type Run} from '@/lib/research-workspace';
import {interpolate, kinds, maxTextFile, policies, sameTextScope, textCopy, type TextCopy, type TextMetadata,
  type CivilDescriptor, type CivilProvenance, type TextPreview, type TextResult, type TextScope} from '@/lib/text-study';

function textError(copy: TextCopy, code: string) {
  return Object.hasOwn(copy.errors, code) ? copy.errors[code as keyof TextCopy['errors']] : copy.errors.invalid_input;
}

function Coverage({copy, metadata}: {copy: TextCopy; metadata: TextMetadata}) {
  return <>
    <dl className="entry-facts">{Object.entries(copy.recordCounts).map(([key, label]) =>
      <div key={key}><dt>{label}</dt><dd>{metadata.counts[key as keyof TextMetadata['counts']]}</dd></div>)}</dl>
    <p>{Object.entries(metadata.languages).map(([key, n]) => `${copy.languages[key as keyof TextCopy['languages']]}: ${n}`).join(' · ')}</p>
    <p>{Object.entries(metadata.kinds).map(([key, n]) => `${copy.kinds[key as keyof TextCopy['kinds']]}: ${n}`).join(' · ')}</p>
    <p>{interpolate(copy.dates, {dated: metadata.dated, first: metadata.first ?? copy.unknown, last: metadata.last ?? copy.unknown,
      selected: metadata.eligible_dated, eligibleFirst: metadata.eligible_first ?? copy.unknown, eligibleLast: metadata.eligible_last ?? copy.unknown})}</p>
    <p>{copy.population}</p>
  </>;
}

function CivilEvidence({copy, data}: {copy: TextCopy; data: CivilProvenance}) {
  if (data.fixture) return <details className="product-disclosure" data-testid="civil-provenance"><summary>{copy.fictional}</summary>
    <p>{copy.civil.sample}: <code>{data.sample_sha256}</code></p></details>;
  return <details className="product-disclosure" data-testid="civil-provenance">
    <summary>{copy.civil.title}</summary>
    <p>{interpolate(copy.civil.coverage, {examined: data.examined, eligible: data.eligible, selected: data.selected,
      first: data.first, last: data.last})}</p>
    <p>{interpolate(copy.civil.sampling, {seed: data.seed, articles: data.articles, publications: data.publications,
      article_limit: data.article_limit, publication_limit: data.publication_limit,
      near_duplicate_skips: data.near_duplicate_skips, diversity_skips: data.diversity_skips})}</p>
    <p>{copy.civil.years} · {Object.entries(data.selected_by_year).map(([year, count]) => `${year}: ${count}`).join(' · ')}</p>
    <p>{copy.civil.screen} · {Object.entries(copy.civil.exclusions).map(([key, label]) =>
      `${label}: ${data.excluded[key] ?? 0}`).join(' · ')}</p>
    <p>{copy.civil.limits}</p>
    <p>{data.artifact} · {data.revision}</p>
    <p>{copy.civil.archive}: <code>{data.archive_sha256}</code></p>
    <p>{copy.civil.sample}: <code>{data.sample_sha256}</code></p>
    <p className="product-source-links"><a href={data.upstream}>Civil Comments / Jigsaw</a> <a href={data.license}>CC0 1.0</a></p>
  </details>;
}

export function TextStudyForm({initial, preparedCivil = false}: {initial?: Draft; preparedCivil?: boolean}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = textCopy[locale];
  const router = useRouter();
  const saved = initial?.scope?.source === 'text' ? initial.scope : null;
  const [draft, setDraft] = useState(initial);
  const [form, setForm] = useState({policy: saved?.policy ?? (preparedCivil ? 'civil_pilot' : ''),
    reference: saved?.reference ?? '', review: saved?.review ?? '',
    language: saved?.language ?? 'en', question: saved?.question ?? 'terms', content: saved?.content ?? (preparedCivil ? 'comment' : 'all'),
    start: saved?.start ?? '', end: saved?.end ?? ''});
  const [file, setFile] = useState<File | null>(null);
  const [attested, setAttested] = useState(false);
  const [preview, setPreview] = useState<TextPreview | null>(null);
  const [civil, setCivil] = useState<CivilDescriptor | null>(null);
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const registered = form.policy === 'civil_pilot';
  useEffect(() => {
    if (!registered) return;
    const controller = new AbortController();
    workspaceRequest<CivilDescriptor>('civil-pilot', {method: 'GET', signal: controller.signal})
      .then(value => {if (!controller.signal.aborted) setCivil(value);}).catch(() => {});
    return () => controller.abort();
  }, [registered]);

  function clear() {setPreview(null); setError(null);}
  function change<K extends keyof typeof form>(key: K, value: typeof form[K]) {
    clear();
    setForm(current => ({...current, [key]: value,
      ...(key === 'language' && value === 'tr' ? {question: 'terms'} : {}),
      ...(key === 'policy' && value === 'civil_pilot' ? {reference: civil?.reference ?? '', review: civil?.review ?? '',
        language: 'en', content: 'comment', start: '', end: ''} : {})}));
    if (key === 'policy' || key === 'reference' || key === 'review') setAttested(false);
  }
  async function claim() {
    if (busy) return;
    setBusy(true);
    clear();
    try {
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'text'}});
      setDraft(current);
      if (!draft) window.history.replaceState(null, '', `/${locale}/research/${current.id}`);
      const value = await workspaceRequest<CivilDescriptor>('civil-pilot', {method: 'POST', data: {code}});
      setCivil(value);
      setForm(fields => ({...fields, reference: value.reference, review: value.review, language: 'en', content: 'comment'}));
    } catch {
      setError('civil_pilot_unavailable');
    } finally {
      setCode('');
      setBusy(false);
    }
  }
  async function submit(execute: boolean) {
    if (busy) return;
    setError(null);
    setBusy(true);
    try {
      if (!attested) throw new Error('permission_required');
      let sha256 = civil?.provenance.sample_sha256;
      let upload = {};
      if (registered) {
        if (!civil) throw new Error('civil_pilot_unavailable');
      } else {
        if (!file) throw new Error('file_required');
        if (!/\.csv$/i.test(file.name) || !file.size || file.size > maxTextFile) throw new Error('invalid_text_file');
        const bytes = await file.arrayBuffer();
        const hash = await crypto.subtle.digest('SHA-256', bytes);
        sha256 = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
        upload = {text_base64: btoa(Array.from(new Uint8Array(bytes), byte => String.fromCharCode(byte)).join(''))};
      }
      if (execute) {
        if (!preview || !draft) throw new Error('text_preview_required');
        if (preview.scope.sha256 !== sha256) throw new Error('text_file_changed');
        const run = await workspaceRequest<Run>('runs', {method: 'POST',
          data: {draft_id: draft.id, version: draft.version, permission: true, ...upload}});
        router.push('/results/' + run.id);
        return;
      }
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'text'}});
      setDraft(current);
      if (!draft) window.history.replaceState(null, '', `/${locale}/research/${current.id}`);
      const scope = {source: 'text', ...form,
        ...(registered && civil ? {reference: civil.reference, review: civil.review} : {}),
        start: form.start || null, end: form.end || null, attested: true, sha256};
      const updated = await workspaceRequest<Draft>('drafts/' + current.id, {method: 'PATCH', data: {version: current.version, scope}});
      setDraft(updated);
      const checked = await workspaceRequest<TextPreview>('drafts/' + current.id + '/text-preview', {method: 'POST',
        data: {version: updated.version, ...upload}});
      if (updated.scope?.source !== 'text' || !sameTextScope(checked.scope, updated.scope)) throw new Error('invalid_input');
      setPreview(checked);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'invalid_input');
    } finally {setBusy(false);}
  }

  return <section id="topic-research" aria-labelledby="text-study-heading">
    {initial && <Link className="entry-link entry-back" href="/research?question=text">← {copy.link}</Link>}
    <header className="entry-title"><h1 id="text-study-heading">{copy.title}</h1><p>{copy.intro}</p></header>
    <form className="study-form" onSubmit={event => {event.preventDefault(); void submit(false);}}>
      <fieldset disabled={busy} aria-busy={busy}>
        <div className="study-form-group">
          <h2>{copy.p1.questionStep}</h2>
          <label htmlFor="text-question">{copy.question}</label>
          <select id="text-question" value={form.question} onChange={event => change('question', event.target.value as TextScope['question'])}>
            <option value="terms">{copy.questions.terms}</option>
            <option value="topics" disabled={form.language !== 'en'}>{copy.questions.topics}</option>
          </select>
        </div>
        <div className="study-form-group">
        <h2>{copy.p1.fileStep}</h2>
        <label htmlFor="text-policy">{copy.p1.rightsStep}</label>
        <select id="text-policy" required value={form.policy} onChange={event => change('policy', event.target.value)}>
          <option value="" disabled>—</option>
          {policies.map(policy => <option key={policy} value={policy}>{copy.policies[policy]}</option>)}
        </select>
        {registered ? <div>
          {!civil ? <>
            <label htmlFor="civil-code">{copy.civil.code}</label>
            <p>{copy.civil.ready}</p>
            <input id="civil-code" type="password" value={code} maxLength={48} autoComplete="off"
              onChange={event => setCode(event.target.value)} />
            <button id="civil-claim" type="button" className="product-secondary" disabled={code.length !== 48} onClick={() => void claim()}>
              {copy.civil.claim}
            </button>
          </> : <CivilEvidence copy={copy} data={civil.provenance} />}
        </div> : <>
        <label htmlFor="text-file">{copy.file}</label>
        <input id="text-file" type="file" accept=".csv,text/csv" aria-describedby="text-file-help"
          onChange={event => {clear(); setFile(event.target.files?.[0] ?? null); setAttested(false);}} />
        <p id="text-file-help">{copy.p1.columnHelp}</p>
        <label htmlFor="text-reference">{copy.reference}</label>
        <input id="text-reference" required maxLength={220} value={form.reference}
          onChange={event => change('reference', event.target.value)} />
        <label htmlFor="text-review">{copy.review}</label>
        <input id="text-review" required pattern="[A-Z][A-Z0-9\-]{3,31}" placeholder="REVIEW-001"
          value={form.review} maxLength={32} onChange={event => change('review', event.target.value)} />
        <details className="product-disclosure">
          <summary>{copy.p1.rightsHelp}</summary>
          <p>{copy.referenceHelp}</p><p>{copy.reviewHelp}</p><p>{copy.fileHelp}</p>
        </details>
        </>}
        <label>{copy.language}<select id="text-language" disabled={registered} value={form.language} onChange={event => change('language', event.target.value as TextScope['language'])}>
            <option value="en">{copy.languages.en}</option><option value="tr">{copy.languages.tr}</option>
        </select></label>
        </div>
        <details className="product-disclosure" id="text-scope">
          <summary>{copy.p1.scopeOptions}</summary>
          <label>{copy.content}<select id="text-content" disabled={registered} value={form.content} onChange={event => change('content', event.target.value as TextScope['content'])}>
            {kinds.map(kind => <option key={kind} value={kind}>{copy.kinds[kind]}</option>)}
          </select></label>
          <div className="study-months">
            <label>{copy.start}<input id="text-start" type="date" value={form.start} onChange={event => change('start', event.target.value)} /></label>
            <label>{copy.end}<input id="text-end" type="date" value={form.end} onChange={event => change('end', event.target.value)} /></label>
          </div>
          <p>{copy.dateHelp}</p>
        </details>
        <label className="study-consent">
          <input id="text-attest" type="checkbox" checked={attested}
            onChange={event => {clear(); setAttested(event.target.checked);}} /> {copy.attest}
        </label>
        <div className="product-actions">
          <button id="text-validate" className="product-secondary" type="submit">{copy.validate}</button>
          {preview && <button id="text-run" className="entry-action" type="button" onClick={() => void submit(true)}>{copy.run}</button>}
        </div>
      </fieldset>
      {busy && <p role="status">{copy.working}</p>}
      {error && <p className="study-error" role="alert">{textError(copy, error)}</p>}
    </form>
    {preview && <section className="product-result-card" data-testid="text-preview" aria-labelledby="text-preview-title">
      <h2 id="text-preview-title">{copy.coverage}</h2>
      <p role="status">{copy.loaded}</p>
      <p>{interpolate(copy.p1.previewSummary, {eligible: preview.metadata.counts.eligible, records: preview.metadata.counts.records})}</p>
      <details className="product-disclosure">
        <summary>{copy.scope}</summary>
        <p>{copy.policies[preview.scope.policy]} · {copy.languages[preview.scope.language]}</p>
        <Coverage copy={copy} metadata={preview.metadata} /><p>{copy.textPrivacy}</p>
      </details>
    </section>}
  </section>;
}

export function TextStudyResult({result, scope, archiveCaution, archiveNote}: {
  result: TextResult; scope: TextScope; archiveCaution?: string; archiveNote?: string;
}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = textCopy[locale];
  const r = useTranslations('ResultPresentation');
  if (result.version !== 'local_text_study_v1' || !sameTextScope(result.scope, scope) ||
      result.fictional !== (scope.policy === 'fictional' || result.civil?.fixture === true) ||
      (scope.policy === 'civil_pilot' && result.civil?.sample_sha256 !== scope.sha256)) return <p role="alert">{copy.errors.invalid_input}</p>;
  const terms = 'items' in result.findings ? result.findings : null;
  const topics = 'status' in result.findings && result.findings.status === 'exploratory' ? result.findings : null;
  const reason = 'status' in result.findings && result.findings.status !== 'exploratory' ? copy.topicLimits[result.findings.status] : copy.noFindings;
  const top = terms?.items[0];
  const answer = result.status === 'insufficient' ? reason
    : terms && top ? interpolate(copy.p1.topTerm, {label: top.term, count: top.documents, total: terms.denominator})
    : topics ? interpolate(copy.p1.modeledScope, {modeled: topics.modeled, eligible: result.metadata.counts.eligible}) : copy.noFindings;
  return <div data-testid="text-study-result">
    <ResearchResultLayout lead={{id: 'text-result', question: copy.questions[scope.question], answer,
      scope: `${copy.languages[scope.language]} · ${copy.kinds[scope.content]}`,
      badge: result.fictional ? copy.fictional : result.civil ? copy.civil.verified : copy.declared}}
      caution={<><p>{r(scope.question === 'topics' ? 'topicMeaning' : 'termMeaning')}</p>{archiveCaution && <p>{archiveCaution}</p>}</>}
      next={<Link className="entry-link" href="/research?question=text">{r('exploreText')}</Link>}
      details={<>
        <p>{copy.policies[scope.policy]} · {scope.reference}{scope.review && ` · ${scope.review}`}</p>
        <p>SHA-256 <code>{scope.sha256}</code></p>
        {scope.start && <p>{scope.start} – {scope.end}</p>}
        <p>{scope.question === 'topics' ? copy.topicsMethod : copy.termsMethod}</p>
        <p>{copy.textPrivacy}</p><p>{copy.unavailable}</p>
        {terms && terms.items.length > 0 && <>
          <h3>{copy.labels}</h3>
          <p>{interpolate(copy.denominator, {total: terms.denominator, alternative: terms.alternative_denominator})}</p>
          <div className="study-robustness-table"><table>
            <thead><tr><th scope="col">{copy.label}</th><th scope="col">{copy.documents}</th><th scope="col">{copy.alternate}</th></tr></thead>
            <tbody>{terms.items.map(item => <tr key={item.term}><th scope="row">{item.term}</th><td>{item.documents}</td>
              <td>{item.alternative ?? copy.withheld}</td></tr>)}</tbody>
          </table></div>
        </>}
        {topics && <>
          <p>{interpolate(copy.unassigned, {n: topics.unassigned})}</p>
          {topics.groups.map((group, index) => group.pair_support !== null && <p key={index}>
            {interpolate(copy.group, {n: index + 1})} · {interpolate(copy.pair, {n: group.pair_support, total: group.documents})}
          </p>)}
          {topics.agreement && <p>{interpolate(copy.agreement, {n: topics.agreement.common_assigned, ari: topics.agreement.ari === null
            ? copy.unknown : new Intl.NumberFormat(locale, {maximumFractionDigits: 4}).format(topics.agreement.ari)})}</p>}
          <ul>{topics.initialization.map(run => <li key={run.seed}>{interpolate(copy.seedAgreement, {seed: run.seed,
            n: run.common_assigned, ari: run.ari === null ? copy.unknown : new Intl.NumberFormat(locale, {maximumFractionDigits: 4}).format(run.ari)})}
            {run.iteration_limit && ` ${copy.iteration}`}</li>)}</ul>
          {topics.iteration_limit && <p>{copy.iteration}</p>}
        </>}
        <section id="text-coverage" aria-labelledby="text-coverage-heading">
          <h3 id="text-coverage-heading">{copy.coverage} · {result.evidence.coverage}</h3>
          <Coverage copy={copy} metadata={result.metadata} />
        </section>
        <p>{copy.scope} · {result.evidence.analysis}</p>
        {result.civil && <CivilEvidence copy={copy} data={result.civil} />}
      </>}>
      {terms && terms.items.length > 0 && <section className="product-result-card" id="text-analysis" aria-labelledby="text-findings">
        <h3 id="text-findings">{copy.p1.leadTerms}</h3>
        <ul className="result-bars">{terms.items.slice(0, 4).map(item => <li key={item.term}>
          <span>{item.term}</span><strong>{interpolate(copy.p1.countShort, {count: item.documents, total: terms.denominator})}</strong>
          <meter min={0} max={terms.denominator} value={item.documents} aria-hidden="true" />
        </li>)}</ul>
        {archiveNote && <p>{archiveNote}</p>}
      </section>}
      {topics && <section className="product-result-card" id="text-analysis" aria-labelledby="text-findings">
        <h3 id="text-findings">{copy.groups}</h3>
        <ul className="result-bars">{topics.groups.map((group, index) => <li key={index}>
          <span>{interpolate(copy.group, {n: index + 1})}</span>
          <strong>{group.documents} · {copy.documents.toLocaleLowerCase(locale)}</strong>
          <p>{group.terms.join(' · ') || copy.withheld}</p>
        </li>)}</ul>
        {topics.iteration_limit && <p>{copy.iteration}</p>}
      </section>}
    </ResearchResultLayout>
  </div>;
}
