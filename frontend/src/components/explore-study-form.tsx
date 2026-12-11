'use client';

import {useEffect, useRef, useState} from 'react';
import {useLocale, useTranslations} from 'next-intl';
import {useRouter} from '@/i18n/navigation';
import {decodeTrendsCsv, inspectTrendsCsv, maxTrendsCsvBytes, resolveExploreImport, TrendsCsvError} from '@/lib/trends-csv';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Draft, type Run} from '@/lib/research-workspace';
import type {JourneyScope} from '@/lib/research-journey-scope';
import {isExploreCountry} from '@/lib/explore-geography';
import {formatTrendsGeography} from '@/lib/trends-live';

const text = {
  tr: {
    title: 'Keşfet CSV dosyasını incele', intro: 'Google Trends Keşfet’ten alınan bir zaman serisini dosyanın kendi tarih ve ölçeğinde inceleyin.',
    question: 'Araştırma sorusu (isteğe bağlı)',
    link: 'Aynı grafiğin özgün Keşfet bağlantısı (isteğe bağlı)', term: 'Dosyadaki arama terimi',
    dates: 'Dosyadaki tarih aralığı', cadence: 'Gözlem sıklığı', measurement: 'Ölçüm ölçeği',
    unidentified: 'Dosyada coğrafya alanı yok.', country: 'Grafikte seçilmiş coğrafya',
    selectCountry: 'Bilinen coğrafyayı seçin', enterCountry: 'İki harfli ülke kodu',
    customCountry: 'Başka ülke', fromFile: 'Dosya başlığından', declared: 'Sizin doğrulamanızla',
    confirmOrigin: 'Bu dosyanın seçili coğrafyada Google Trends Keşfet’ten alınan 0–100 arama ilgisi çıktısı olduğunu doğruluyorum.',
    scaleUnconfirmed: 'Ölçeği aşağıdan doğrulayın.',
    observationCount: 'gözlem', minutes: 'dk aralıklarla',
    linkHelp: 'Bağlantıyı boş bırakırsanız analiz yalnızca CSV’ye dayanır.',
    matched: 'Bağlantı dosyanın terimi, coğrafyası ve tarih kapsamıyla eşleşiyor.',
    relative: 'Bağlantı hareketli bir dönem seçiyor. Analizde dışa aktarılan dosyanın tarihleri ve gözlem sıklığı kullanılır.',
    csvOnly: 'Kaynak kaydı yalnızca CSV’ye dayanır.',
    linkScope: 'Bağlantı, desteklenen sabit tarih aralığına veya hareketli Keşfet dönemine uymuyor.',
    linkDates: 'Bağlantının tarih kapsamı dosyadaki gözlemlerle uyuşmuyor. Dosya tarihleri korunur.',
    linkEncoding: 'Bağlantıdaki arama terimi iki kez kodlanmış.',
    removeLink: 'Bağlantıyı kaldır',
    continueWithoutLink: 'Bağlantıyı kaldır ve CSV ile çalıştır',
    permission: 'Bu dosyayı analiz için kullanmaya yetkim var.',
    fileDates: 'Analiz, dosyanın kendi tarih aralığını kullanır.',
    format: {subdaily: 'Gün içi', daily: 'Günlük', weekly: 'Haftalık', monthly: 'Aylık', yearly: 'Yıllık'},
  },
  en: {
    title: 'Study an Explore CSV file', intro: 'Study a Google Trends Explore time series in the period and scale of its export.',
    question: 'Research question (optional)',
    link: 'Original Explore link for the same chart (optional)', term: 'Search term in the file',
    dates: 'Date range in the file', cadence: 'Observation interval', measurement: 'Measurement scale',
    unidentified: 'The file has no geography field.', country: 'Geography selected in the chart',
    selectCountry: 'Select the known geography', enterCountry: 'Two-letter country code',
    customCountry: 'Other country', fromFile: 'From the file header', declared: 'Provided by you',
    confirmOrigin: 'I confirm that this file is a Google Trends Explore 0–100 search-interest export for the selected geography.',
    scaleUnconfirmed: 'Confirm the scale below.',
    observationCount: 'observations', minutes: 'minute intervals',
    linkHelp: 'Leave the link empty to base the analysis on the CSV alone.',
    matched: 'The link matches the file’s term, geography and date scope.',
    relative: 'The link selects a rolling period. The analysis uses the dates and sampling interval in the export.',
    csvOnly: 'Source attribution is based on the CSV alone.',
    linkScope: 'The link does not specify a supported fixed-range or rolling Explore period.',
    linkDates: 'The dates in the link do not match the observations in the file. The file’s timestamps are preserved.',
    linkEncoding: 'The link’s search term is encoded twice.',
    removeLink: 'Remove link',
    continueWithoutLink: 'Remove link and run with CSV only',
    permission: 'I have permission to use this file for analysis.',
    fileDates: 'The study uses the date range in this file.',
    format: {subdaily: 'Subdaily', daily: 'Daily', weekly: 'Weekly', monthly: 'Monthly', yearly: 'Yearly'},
  },
};

type Prepared = {bytes: Uint8Array<ArrayBuffer>; fingerprint: string; metadata: ReturnType<typeof inspectTrendsCsv>};
type ReferenceKind = ReturnType<typeof resolveExploreImport>['scope']['reference_kind'];
const legacyCodes = new Set(['link', 'scope', 'file', 'encoding', 'format', 'structure', 'metadata', 'parser', 'periods', 'values', 'size']);
const referenceErrors = new Set(['csv_link', 'csv_scope', 'csv_link_encoding', 'csv_term_mismatch', 'csv_geography_mismatch', 'csv_date_mismatch']);

export function ExploreStudyForm({initial, journey, active = true}: {initial?: Draft; journey?: JourneyScope; active?: boolean}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = workspaceCopy[locale];
  const label = text[locale];
  const t = useTranslations('TopicResearch.importedTrends.errors');
  const csvText = useTranslations('TopicResearch.importedTrends');
  const router = useRouter();
  const prior = initial?.scope?.source === 'explore' ? initial.scope : null;
  const [draft, setDraft] = useState(initial);
  const [localQuestion, setLocalQuestion] = useState(prior?.question ?? '');
  const [url, setUrl] = useState(prior?.reference_kind === 'reconstructed' ? '' : prior?.url ?? '');
  const defaultRegion = prior?.geography_source === 'owner_confirmed' ? prior.regions[0] : '';
  const displayedRegions = ['TR', 'US', 'GB', 'DE', 'worldwide'];
  const [region, setRegion] = useState(!defaultRegion || displayedRegions.includes(defaultRegion) ? defaultRegion : 'other');
  const [other, setOther] = useState(defaultRegion);
  const [file, setFile] = useState<Prepared | null>(null);
  const [permission, setPermission] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [validated, setValidated] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState('');
  const [linkError, setLinkError] = useState('');
  const [referenceKind, setReferenceKind] = useState<ReferenceKind | null>(null);
  const selection = useRef(0);
  const running = useRef<AbortController | null>(null);
  const displayRegion = (code: string) => code === 'worldwide' ? csvText('worldwide') : isExploreCountry(code) ? formatTrendsGeography(code, locale) : code;
  const needsGeography = Boolean(file && !file.metadata.regions);
  const country = region === 'other' ? other.trim().toUpperCase() : region;
  const question = (journey?.question ?? localQuestion).trim();
  const scopeKey = JSON.stringify([active, question]);
  const [formScope, setFormScope] = useState(scopeKey);
  if (formScope !== scopeKey) {
    setFormScope(scopeKey);
    setError('');
    setLinkError('');
    setReferenceKind(null);
    setValidated(false);
    setPermission(false);
    setConfirmed(false);
  }
  useEffect(() => () => running.current?.abort(), [scopeKey]);

  function clearReview() {
    setError(''); setLinkError(''); setReferenceKind(null); setValidated(false);
  }

  function changed() {clearReview(); setPermission(false); setConfirmed(false);}

  function displayError(failure: unknown, reference = '') {
    const code = failure instanceof TrendsCsvError ? 'csv_' + failure.code
      : failure instanceof WorkspaceError ? failure.message : 'csv_file';
    if (reference.trim() && referenceErrors.has(code)) {
      setReferenceKind(null);
      setLinkError(code);
    } else {
      setError(code);
    }
  }

  async function chooseFile(selected: File | undefined) {
    const current = ++selection.current;
    setFile(null);
    changed();
    setReading(Boolean(selected));
    if (!selected) return;
    try {
      if (!/\.csv$/i.test(selected.name)) throw new TrendsCsvError('file');
      if (selected.size > maxTrendsCsvBytes) throw new TrendsCsvError('size');
      const raw = await selected.arrayBuffer();
      const metadata = inspectTrendsCsv(decodeTrendsCsv(raw));
      const digest = await crypto.subtle.digest('SHA-256', raw);
      const fingerprint = Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, '0')).join('');
      if (selection.current === current) setFile({bytes: new Uint8Array(raw), fingerprint, metadata});
    } catch (failure) {
      if (selection.current === current) displayError(failure);
    } finally {
      if (selection.current === current) setReading(false);
    }
  }

  function sourceScope(reference: string) {
    if (!file) throw new WorkspaceError('file_required');
    if (needsGeography && country !== 'worldwide' && !isExploreCountry(country)) throw new WorkspaceError('csv_geography_required');
    return resolveExploreImport(decodeTrendsCsv(file.bytes.buffer), {
      ...(reference.trim() && {url: reference.trim()}),
      ...(needsGeography && {declaredRegion: country}),
    }).scope;
  }

  async function submit(execute: boolean, reference = url) {
    if (running.current || reading || !active) return;
    const controller = new AbortController();
    running.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]);
    setBusy(true);
    setError('');
    setLinkError('');
    try {
      if (!file) throw new WorkspaceError('file_required');
      if (needsGeography && !confirmed) throw new WorkspaceError('csv_geography_required');
      const scope = sourceScope(reference);
      setReferenceKind(scope.reference_kind);
      if (execute && !permission) throw new WorkspaceError('permission_required');
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'explore'}, signal});
      if (controller.signal.aborted) return;
      setDraft(current);
      const updated = await workspaceRequest<Draft>('drafts/' + current.id, {method: 'PATCH', data: {version: current.version, scope: {
        source: 'explore', ...scope, sha256: file.fingerprint, ...(question && {question}),
      }}, signal});
      if (controller.signal.aborted) return;
      setDraft(updated);
      setValidated(true);
      if (!execute) return;
      const run = await workspaceRequest<Run>('runs', {method: 'POST', data: {
        draft_id: updated.id, version: updated.version, permission: true,
        csv_base64: btoa(Array.from(file.bytes, byte => String.fromCharCode(byte)).join('')), csv_scope: scope,
      }, signal});
      if (!controller.signal.aborted) {
        router.push('/results/' + run.id);
        journey?.finishQuestion?.();
      }
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure instanceof WorkspaceError && ['not_found', 'draft_changed'].includes(failure.message)) setDraft(undefined);
      displayError(failure, reference);
    } finally {
      running.current = null; setBusy(false);
    }
  }

  const errorText = error.startsWith('csv_') && legacyCodes.has(error.slice(4))
    ? t(error.slice(4) as Parameters<typeof t>[0]) : workspaceMessage(copy, error);
  const linkIssue = linkError === 'csv_scope' ? label.linkScope : linkError === 'csv_date_mismatch' ? label.linkDates
    : linkError === 'csv_link_encoding' ? label.linkEncoding : workspaceMessage(copy, linkError);
  const linkStatus = referenceKind === 'original' ? label.matched : referenceKind === 'relative' ? label.relative
    : referenceKind === 'csv_only' || (file && !url.trim()) ? label.csvOnly : null;

  return <section id="topic-research" aria-labelledby="workspace-heading" data-draft-id={draft?.id}>
    <header className="entry-title"><h2 id="workspace-heading">{label.title}</h2><p>{label.intro}</p></header>
    <form className="study-form" noValidate onSubmit={event => {event.preventDefault(); void submit(true);}}>
      <fieldset disabled={busy}>
        {!journey && <label htmlFor="explore-question">{label.question}
          <input id="explore-question" value={localQuestion} maxLength={240} onChange={event => setLocalQuestion(event.target.value)} />
        </label>}
        <label htmlFor="study-file">{copy.file}</label>
        <input id="study-file" type="file" accept=".csv,text/csv" aria-describedby="file-help"
          onChange={event => void chooseFile(event.target.files?.[0])} />
        <p id="file-help">{!file && prior ? copy.noFile : copy.fileHelp}</p>
        {file && <dl className="study-preview" aria-live="polite" data-testid="explore-file-scope">
          <div><dt>{label.term}</dt><dd>{file.metadata.term}</dd></div>
          <div><dt>{copy.country}</dt><dd>{file.metadata.regions?.map(displayRegion).join(' / ') ||
            (country && confirmed ? `${displayRegion(country)} · ${label.declared}` : label.unidentified)}</dd></div>
          <div><dt>{label.dates}{file.metadata.interval === 'subdaily' && ' (UTC)'}</dt><dd>{file.metadata.start} – {file.metadata.end}</dd></div>
          <div><dt>{label.cadence}</dt><dd>{label.format[file.metadata.interval]}
            {file.metadata.stepMinutes !== undefined && ` · ${file.metadata.stepMinutes} ${label.minutes}`} · {file.metadata.observations} {label.observationCount}</dd></div>
          <div><dt>{label.measurement}</dt><dd>{file.metadata.regions || confirmed ? csvText('measurement') : label.scaleUnconfirmed}</dd></div>
        </dl>}
        {file && <p>{label.fileDates}</p>}
        {needsGeography && <>
          <label htmlFor="explore-country">{label.country}</label>
          <select id="explore-country" value={region} onChange={event => {setRegion(event.target.value); changed();}}>
            <option value="">{label.selectCountry}</option>
            {displayedRegions.map(code => <option key={code} value={code}>{displayRegion(code)}</option>)}
            <option value="other">{label.customCountry}</option>
          </select>
          {region === 'other' && <label htmlFor="explore-other-country">{label.enterCountry}
            <input id="explore-other-country" value={other} maxLength={2} onChange={event => {setOther(event.target.value); changed();}} />
          </label>}
          <label className="study-consent"><input id="explore-confirm-origin" type="checkbox" checked={confirmed}
            onChange={event => {setConfirmed(event.target.checked); setError('');}} />{label.confirmOrigin}</label>
        </>}
        <label htmlFor="study-link">{label.link}</label>
        <div className="study-inline">
          <input id="study-link" type="url" maxLength={2048} value={url} aria-invalid={Boolean(linkError)}
            aria-describedby={linkError ? 'study-link-help study-link-error' : 'study-link-help'}
            onChange={event => {setUrl(event.target.value); clearReview();}} />
          <button type="button" className="product-secondary" disabled={reading} onClick={() => {
            clearReview();
            try {setReferenceKind(sourceScope(url).reference_kind);} catch (failure) {displayError(failure, url);}
          }}>{copy.checkLink}</button>
        </div>
        <p id="study-link-help">{label.linkHelp}</p>
        {active && linkError && <div>
          <p id="study-link-error" className="study-error" role="alert">{linkIssue}</p>
          <button type="button" className="product-secondary" onClick={() => {
            setUrl(''); clearReview();
            if (permission) void submit(true, '');
          }}>{permission ? label.continueWithoutLink : label.removeLink}</button>
        </div>}
        {linkStatus && !linkError && <p aria-live="polite">{linkStatus}</p>}
        <label className="study-consent"><input type="checkbox" id="explore-use-file" checked={permission}
          onChange={event => setPermission(event.target.checked)} />{label.permission}</label>
        <div className="product-actions">
          <button className="entry-action" type="submit" disabled={reading || !file}>{copy.run}</button>
          <button className="product-secondary" type="button" disabled={reading || !file} onClick={() => void submit(false)}>{copy.review}</button>
        </div>
      </fieldset>
      {reading && <p role="status">{csvText('reading')}</p>}
      {busy && <p role="status">{copy.save}</p>}
      {!busy && validated && !error && !linkError && <p role="status">{copy.prepared}</p>}
      {active && error && <p className="study-error" role="alert">{errorText}</p>}
    </form>
  </section>;
}
