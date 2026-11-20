import {makeCatalog, type TrendsLocalStatus} from './research-catalog';
import {isResearchEnabled} from './topic-research';

export function isLocalCatalogRequest(headers: Pick<Headers, 'get'>) {
  const fetchSite = headers.get('sec-fetch-site');
  return isResearchEnabled(process.env.NODE_ENV, process.env.HISSIYAT_LOCAL_RESEARCH)
    && /^127\.0\.0\.1(?::[0-9]{1,5})?$/.test(headers.get('host') ?? '')
    && (!fetchSite || fetchSite === 'none' || fetchSite === 'same-origin');
}

export async function getResearchCatalog(headers: Pick<Headers, 'get'>) {
  if (!isLocalCatalogRequest(headers)) return makeCatalog(false, 'read_only');

  let state: TrendsLocalStatus = 'unknown';
  const port = process.env.HISSIYAT_LOCAL_RESEARCH_PORT ?? process.env.HISSIYAT_LOCAL_ANALYSIS_PORT ?? '8000';
  if (/^[1-9][0-9]{0,4}$/.test(port) && Number(port) <= 65535) {
    try {
      const response = await fetch(`http://127.0.0.1:${port}/api/v1/local/research/catalog-status`, {
        headers: {'X-Hissiyat-Local-Research': '1'}, cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(750),
      });
      if (response.ok) {
        const data: unknown = await response.json();
        if (data && typeof data === 'object' && 'credential_configured' in data && 'scope_armed' in data
            && typeof data.credential_configured === 'boolean' && typeof data.scope_armed === 'boolean') {
          state = {credential_configured: data.credential_configured, scope_armed: data.scope_armed};
        }
      }
    } catch { /* Catalog discovery always remains usable without the research service. */ }
  }
  return makeCatalog(true, state);
}
