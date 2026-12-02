'use client';

import {createContext, useCallback, useContext, useMemo, useState, type ReactNode} from 'react';
import {useLocale} from 'next-intl';
import type {EventAnalystResponse} from '@/lib/event-analyst';
import type {DiscourseBriefResponse} from '@/lib/live-discourse';
import {buildJsonExport, buildMarkdownBriefing, exportFilename} from '@/lib/research-export';
import type {Run} from '@/lib/research-workspace';
import type {GlobalAttentionResponse} from '@/lib/world-geo';

type ExportContextValue = {
  eventAnalyses: EventAnalystResponse[];
  discourseBrief: DiscourseBriefResponse | null;
  geoMap: GlobalAttentionResponse | null;
  registerEventAnalysis: (result: EventAnalystResponse) => void;
  registerDiscourseBrief: (brief: DiscourseBriefResponse) => void;
  registerGeoMap: (geo: GlobalAttentionResponse) => void;
};

const ResearchExportContext = createContext<ExportContextValue | null>(null);

export function ResearchExportProvider({children}: {children: ReactNode}) {
  const [eventAnalyses, setEventAnalyses] = useState<EventAnalystResponse[]>([]);
  const [discourseBrief, setDiscourseBrief] = useState<DiscourseBriefResponse | null>(null);
  const [geoMap, setGeoMap] = useState<GlobalAttentionResponse | null>(null);

  const registerEventAnalysis = useCallback((result: EventAnalystResponse) => {
    setEventAnalyses(prev => {
      const key = `${result.mode}:${result.target_date ?? 'all'}`;
      const filtered = prev.filter(item => `${item.mode}:${item.target_date ?? 'all'}` !== key);
      return [...filtered, result];
    });
  }, []);

  const registerDiscourseBrief = useCallback((brief: DiscourseBriefResponse) => {
    setDiscourseBrief(brief);
  }, []);

  const registerGeoMap = useCallback((geo: GlobalAttentionResponse) => {
    setGeoMap(geo);
  }, []);

  const value = useMemo(
    () => ({eventAnalyses, discourseBrief, geoMap, registerEventAnalysis, registerDiscourseBrief, registerGeoMap}),
    [eventAnalyses, discourseBrief, geoMap, registerEventAnalysis, registerDiscourseBrief, registerGeoMap],
  );

  return <ResearchExportContext.Provider value={value}>{children}</ResearchExportContext.Provider>;
}

export function useRegisterEventAnalysis() {
  const ctx = useContext(ResearchExportContext);
  return ctx?.registerEventAnalysis;
}

export function useRegisterDiscourseBrief() {
  const ctx = useContext(ResearchExportContext);
  return ctx?.registerDiscourseBrief;
}

export function useRegisterGeoMap() {
  const ctx = useContext(ResearchExportContext);
  return ctx?.registerGeoMap;
}

const toolbarCopy = {
  tr: {
    label: 'Araştırma Raporunu Dışa Aktar',
    markdown: 'Markdown (.md)',
    json: 'JSON (.json)',
    pdf: 'PDF / Yazdır',
    aiIncluded: 'AI özeti dahil',
    privacyHint: 'Ham paylaşımlar ve @kullanıcılar dışa aktarıma dahil edilmez',
  },
  en: {
    label: 'Export Research Briefing',
    markdown: 'Markdown (.md)',
    json: 'JSON (.json)',
    pdf: 'Print / Save PDF',
    aiIncluded: 'AI brief included',
    privacyHint: 'Raw posts and @handles are excluded from exports',
  },
} as const;

function triggerDownload(content: string, mimeType: string, filename: string) {
  const blob = new Blob([content], {type: mimeType});
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function ExportToolbar({run}: {run: Run}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = toolbarCopy[locale];
  const ctx = useContext(ResearchExportContext);
  const aiCount = (ctx?.eventAnalyses.filter(a => a.analysis !== null).length ?? 0)
    + (ctx?.discourseBrief?.brief ? 1 : 0);

  function downloadMarkdown() {
    const md = buildMarkdownBriefing(run, locale, {
      eventAnalyses: ctx?.eventAnalyses,
      discourseBrief: ctx?.discourseBrief,
      geoMap: ctx?.geoMap,
    });
    triggerDownload(md, 'text/markdown;charset=utf-8', exportFilename(run, 'md'));
  }

  function downloadJson() {
    const json = buildJsonExport(run, {
      eventAnalyses: ctx?.eventAnalyses,
      discourseBrief: ctx?.discourseBrief,
      geoMap: ctx?.geoMap,
    });
    triggerDownload(json, 'application/json;charset=utf-8', exportFilename(run, 'json'));
  }

  return (
    <div className="export-toolbar no-print" role="region" aria-label={copy.label} data-testid="export-toolbar">
      <div className="export-toolbar-info">
        <strong>{copy.label}</strong>
        <span className="export-toolbar-hint">{copy.privacyHint}</span>
        {aiCount > 0 && <span className="export-ai-pill">✓ {copy.aiIncluded}</span>}
      </div>
      <div className="export-toolbar-actions">
        <button type="button" className="product-secondary" data-testid="export-md-btn" onClick={downloadMarkdown}>
          {copy.markdown}
        </button>
        <button type="button" className="product-secondary" data-testid="export-json-btn" onClick={downloadJson}>
          {copy.json}
        </button>
        <button type="button" className="entry-action" data-testid="export-pdf-btn" onClick={() => window.print()}>
          {copy.pdf}
        </button>
      </div>
    </div>
  );
}
