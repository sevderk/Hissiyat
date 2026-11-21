'use client';

import {useRef, useState} from 'react';
import {useLocale, useTranslations} from 'next-intl';
import {useRouter} from '@/i18n/navigation';
import {buildExploreLink, decodeTrendsCsv, importTrendsCsv, inspectTrendsCsv, maxTrendsCsvBytes, readExploreLink, TrendsCsvError} from '@/lib/trends-csv';
import {workspaceCopy, workspaceMessage, workspaceRequest, WorkspaceError, type Draft, type Run} from '@/lib/research-workspace';
import type {JourneyScope} from '@/lib/research-journey-scope';
import {isExploreCountry} from '@/lib/explore-geography';

const text = {
  tr: {
    title: 'Keşfet CSV dosyasını incele', intro: 'Google Trends Keşfet’ten alınan bir zaman serisini dosyanın kendi tarih ve ölçeğinde inceleyin.',
    question: 'Araştırma sorusu veya konu', required: 'Araştırma sorusunu veya konuyu yazın.',
    link: 'Aynı grafiğin özgün Keşfet bağlantısı (isteğe bağlı)', term: 'Dosyadaki arama terimi',
    dates: 'Dosyadaki tarih aralığı (UTC)', cadence: 'Gözlem sıklığı', measurement: 'Ölçüm ölçeği',
    unidentified: 'Dosyada coğrafya alanı yok.', country: 'Grafikte seçilmiş coğrafya',
    selectCountry: 'Bilinen coğrafyayı seçin', enterCountry: 'İki harfli ülke kodu',
    customCountry: 'Başka ülke', fromFile: 'Dosya başlığından', declared: 'Sizin doğrulamanızla',
    confirmOrigin: 'Bu dosyanın seçili coğrafyada Google Trends Keşfet’ten alınan 0–100 arama ilgisi çıktısı olduğunu doğruluyorum.',
    reconstructed: 'Özgün bağlantı boş bırakılırsa dosya kapsamından bir Keşfet bağlantısı oluşturulur.',
    multiLink: 'Birden fazla coğrafya içeren dosya için aynı grafiğin özgün bağlantısını girin.',
    useDates: 'Dosyanın tarihlerini kullan', outside: 'Bu yöntem dosyadaki tarih aralığının tamamını analiz eder.',
    format: {subdaily: 'Gün içi', daily: 'Günlük', weekly: 'Haftalık', monthly: 'Aylık', yearly: 'Yıllık'},
  },
  en: {
    title: 'Study an Explore CSV file', intro: 'Study a Google Trends Explore time series in the period and scale of its export.',
    question: 'Research question or topic', required: 'Enter a research question or topic.',
    link: 'Original Explore link for the same chart (optional)', term: 'Search term in the file',
    dates: 'Date range in the file (UTC)', cadence: 'Observation interval', measurement: 'Measurement scale',
    unidentified: 'The file has no geography field.', country: 'Geography selected in the chart',
    selectCountry: 'Select the known geography', enterCountry: 'Two-letter country code',
    customCountry: 'Other country', fromFile: 'From the file header', declared: 'Provided by you',
    confirmOrigin: 'I confirm that this file is a Google Trends Explore 0–100 search-interest export for the selected geography.',
    reconstructed: 'Leave the original link blank to build an Explore reference from the file scope.',
    multiLink: 'Enter the original link for an export with more than one geography.',
    useDates: 'Use the file dates', outside: 'This method analyzes the full date range in the file.',
    format: {subdaily: 'Subdaily', daily: 'Daily', weekly: 'Weekly', monthly: 'Monthly', yearly: 'Yearly'},
  },
};

type Prepared = {bytes: Uint8Array<ArrayBuffer>; fingerprint: string; metadata: ReturnType<typeof inspectTrendsCsv>};
const legacyCodes = new Set(['link', 'scope', 'file', 'encoding', 'format', 'structure', 'metadata', 'parser', 'periods', 'values', 'size']);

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
  const [permissionQuestion, setPermissionQuestion] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [validated, setValidated] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState('');
  const selection = useRef(0);
  const running = useRef(false);
  const regionNames = new Intl.DisplayNames(locale, {type: 'region'});
  const displayRegion = (code: string) => code === 'worldwide' ? csvText('worldwide') : isExploreCountry(code) ? regionNames.of(code) : code;
  const needsGeography = Boolean(file && !file.metadata.regions);
  const country = region === 'other' ? other.trim().toUpperCase() : region;
  const question = (journey?.question ?? localQuestion).trim();
  const permission = permissionQuestion === question;
  const questionReady = Boolean(question) || !journey;
  const firstDay = file?.metadata.start.slice(0, 10);
  const lastDay = file?.metadata.end.slice(0, 10);
  const needsDateConfirmation = Boolean(journey && file && (journey.start || journey.end)
    && (journey.start !== firstDay || journey.end !== lastDay));

  function changed() {setError(''); setValidated(false); setPermissionQuestion(null); setConfirmed(false);}

  function displayError(failure: unknown) {
    setError(failure instanceof TrendsCsvError ? 'csv_' + failure.code
      : failure instanceof WorkspaceError ? failure.message : 'csv_file');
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

  function verifyLink() {
    if (!file) throw new WorkspaceError('file_required');
    const {metadata, bytes} = file;
    const reference = url.trim();
    const selectedRegion = metadata.regions?.[0] ?? country;
    if (!reference && (metadata.regions?.length ?? 0) > 1) throw new WorkspaceError('explore_multiseries_link');
    if (needsGeography && country !== 'worldwide' && !isExploreCountry(country)) throw new WorkspaceError('csv_geography_required');
    const scope = readExploreLink(reference || buildExploreLink({
      term: metadata.term, start: metadata.start.slice(0, 10), end: metadata.end.slice(0, 10), region: selectedRegion, language: locale,
    }));
    if (needsGeography && (scope.regions.length !== 1 || scope.regions[0] !== country)) throw new WorkspaceError('csv_geography_mismatch');
    importTrendsCsv(decodeTrendsCsv(bytes.buffer), scope, {allowUnlabelledGeography: needsGeography});
    return scope;
  }

  async function submit(execute: boolean) {
    if (running.current || reading || !active) return;
    if (!questionReady) {setError('question_required'); return;}
    if (needsDateConfirmation) {setError('explore_use_dates'); return;}
    running.current = true;
    setBusy(true);
    setError('');
    try {
      const scope = verifyLink();
      if (!file || (needsGeography && !confirmed) || (execute && !permission)) throw new WorkspaceError('permission_required');
      const current = draft ?? await workspaceRequest<Draft>('drafts', {method: 'POST', data: {source: 'explore'}});
      setDraft(current);
      const updated = await workspaceRequest<Draft>('drafts/' + current.id, {method: 'PATCH', data: {version: current.version, scope: {
        source: 'explore', url: scope.url, sha256: file.fingerprint, ...(question && {question}),
        ...(needsGeography && {geography_source: 'owner_confirmed'}), ...(!url.trim() && {reference_kind: 'reconstructed'}),
      }}});
      setDraft(updated);
      setValidated(true);
      if (!execute) return;
      const run = await workspaceRequest<Run>('runs', {method: 'POST', data: {
        draft_id: updated.id, version: updated.version, permission: true,
        csv_base64: btoa(Array.from(file.bytes, byte => String.fromCharCode(byte)).join('')), url: scope.url,
        ...(needsGeography && {allow_unlabelled_geography: true}),
        ...(!url.trim() && {reference_kind: 'reconstructed'}),
      }});
      router.push('/results/' + run.id);
    } catch (failure) {
      if (failure instanceof WorkspaceError && ['not_found', 'draft_changed'].includes(failure.message)) setDraft(undefined);
      displayError(failure);
    } finally {
      running.current = false; setBusy(false);
    }
  }

  const errorText = error === 'question_required' ? label.required : error === 'explore_use_dates' ? label.outside
    : error === 'explore_multiseries_link' ? label.multiLink : error.startsWith('csv_') && legacyCodes.has(error.slice(4))
      ? t(error.slice(4) as Parameters<typeof t>[0]) : workspaceMessage(copy, error);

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
          <div><dt>{label.dates}</dt><dd>{file.metadata.start} – {file.metadata.end}</dd></div>
          <div><dt>{label.cadence}</dt><dd>{label.format[file.metadata.interval]} · {file.metadata.observations}</dd></div>
          <div><dt>{label.measurement}</dt><dd>{file.metadata.regions || confirmed ? csvText('measurement') : label.unidentified}</dd></div>
        </dl>}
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
          <input id="study-link" type="url" maxLength={2048} value={url} onChange={event => {setUrl(event.target.value); changed();}} />
          <button type="button" className="product-secondary" disabled={reading} onClick={() => {
            setError(''); setValidated(false);
            try {verifyLink(); setValidated(true);} catch (failure) {displayError(failure);}
          }}>{copy.checkLink}</button>
        </div>
        <p>{label.reconstructed}</p>
        {needsDateConfirmation && file && firstDay && lastDay && <div className="entry-note">
          <p>{label.outside} {file.metadata.start} – {file.metadata.end}</p>
          <button type="button" className="product-secondary" onClick={() => {
            journey?.setDates(firstDay, lastDay);
            setError('');
          }}>{label.useDates}</button>
        </div>}
        <label className="study-consent"><input type="checkbox" id="explore-use-file" checked={permission}
          onChange={event => setPermissionQuestion(event.target.checked ? question : null)} />{copy.permission}</label>
        <div className="product-actions">
          <button className="entry-action" type="submit" disabled={reading || !file}>{copy.run}</button>
          <button className="product-secondary" type="button" disabled={reading || !file} onClick={() => void submit(false)}>{copy.review}</button>
        </div>
      </fieldset>
      {reading && <p role="status">{csvText('reading')}</p>}
      {busy && <p role="status">{copy.save}</p>}
      {!busy && validated && !error && <p role="status">{copy.prepared}</p>}
      {active && error && <p className="study-error" role="alert">{errorText}</p>}
    </form>
  </section>;
}
