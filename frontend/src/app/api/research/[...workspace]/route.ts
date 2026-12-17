import {createHash} from 'node:crypto';
import {NextResponse, type NextRequest} from 'next/server';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {parseCsvStudy} from '@/lib/imported-evidence';
import {readExploreLink, TrendsCsvError, type ExploreImportScope} from '@/lib/trends-csv';
import {interpretationVersion, projectAIInterpretation, projectEvidencePackage} from '@/lib/research-interpretation';
import {projectInsightPlan} from '@/lib/research-insights';
import {projectRobustnessPlan} from '@/lib/research-robustness';

const noStore = {'Cache-Control': 'no-store'};
const sessionHeader = 'X-Hissiyat-Workspace-Session';
const workspaceProtocol = 'research-workspace-v17';
const sessionCreatePaths = new Set(['drafts', 'runs/unified-360', 'runs/text-lab', 'runs/compare-live']);
const ownerCookie = 'hissiyat_research_history';
const ownerPattern = /^[a-f0-9]{64}$/;
const id = '[a-f0-9]{32}';
const historyQueryKeys = new Set(['q', 'kind', 'language', 'pinned_only']);
const pulseQueryKeys = new Set(['region', 'period', 'locale']);
const routes: Record<string, RegExp> = {
  GET: new RegExp(`^(runs|history|pulse|runs/${id}(?:/insights/${id}(?:/robustness)?)?|drafts/${id}|cases/polis|capabilities|civil-pilot)$`),
  POST: new RegExp(`^(trends-review|geo-map|pulse/explain|pulse/stream|pulse/annual-brief|translate-excerpts|drafts|drafts/${id}/(?:text-preview|wiki-preview)|runs|runs/unified-360|runs/compare-live|runs/text-lab|runs/${id}/(save|cancel|explain-date|ai-brief|discourse-brief|text-brief|compare-brief|geo-map|interpretation|series-interpretation|insights/${id}(?:/robustness)?/interpretation)|cases/polis/interpretation|civil-pilot)$`),
  PATCH: new RegExp(`^(drafts/${id}|history/${id})$`),
  DELETE: new RegExp(`^(runs/${id}|history/${id})$`),
};
const fail = (status: number, code: string) => NextResponse.json({code}, {status, headers: noStore});
const sha = (data: Uint8Array) => createHash('sha256').update(data).digest('hex');

export function classifyProxyFetchError(error: unknown) {
  const errObj = error as {name?: string; code?: string; cause?: {code?: string; name?: string}} | null;
  const name = errObj?.name ?? '';
  const causeCode = errObj?.cause?.code ?? errObj?.code ?? '';
  if (causeCode === 'ECONNREFUSED' || causeCode === 'ENOTFOUND' || causeCode === 'EHOSTUNREACH') {
    return fail(503, 'backend_unavailable');
  }
  if (
    name === 'TimeoutError' ||
    name === 'AbortError' ||
    causeCode === 'ETIMEDOUT' ||
    causeCode === 'UND_ERR_HEADERS_TIMEOUT' ||
    causeCode === 'UND_ERR_BODY_TIMEOUT' ||
    causeCode === 'UND_ERR_CONNECT_TIMEOUT'
  ) {
    return fail(504, 'upstream_timeout');
  }
  return fail(502, 'upstream_error');
}

const csvScopeKeys = ['term', 'start', 'end', 'regions', 'url', 'geography_source', 'reference_kind'];
function isCsvScope(value: unknown): value is ExploreImportScope {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const fields = value as Record<string, unknown>;
  return Object.keys(fields).length === csvScopeKeys.length && Object.keys(fields).every(key => csvScopeKeys.includes(key)) &&
    typeof fields.term === 'string' && typeof fields.start === 'string' && typeof fields.end === 'string' &&
    Array.isArray(fields.regions) && fields.regions.length >= 1 && fields.regions.length <= 2 &&
    fields.regions.every(region => typeof region === 'string') &&
    (fields.geography_source === 'file' || fields.geography_source === 'owner_confirmed') &&
    (fields.reference_kind === 'csv_only' ? fields.url === null
      : (fields.reference_kind === 'original' || fields.reference_kind === 'relative') && typeof fields.url === 'string');
}

function exploreScope(scope: unknown) {
  if (!scope || typeof scope !== 'object' || !('source' in scope) || scope.source !== 'explore'
      || !('sha256' in scope) || typeof scope.sha256 !== 'string' || !ownerPattern.test(scope.sha256)) {
    throw new Error('invalid_input');
  }
  const {source, sha256, question, ...metadata} = scope as Record<string, unknown>;
  if (isCsvScope(metadata)) return {source, sha256, question, ...metadata};
  const {url, ...declared} = metadata;
  if (typeof url !== 'string' || Object.keys(declared).some(key => !['geography_source', 'reference_kind'].includes(key))) {
    throw new Error('invalid_input');
  }
  return {source, sha256, question, ...declared, ...readExploreLink(url)};
}

async function readBody(request: NextRequest, limit: number) {
  if (!request.body || request.headers.get('content-type')?.split(';')[0].trim().toLowerCase() !== 'application/json'
      || request.headers.has('content-encoding')) throw new Error('invalid_input');
  const chunks = [];
  let size = 0;
  let timeout = false;
  const reader = request.body.getReader();
  const timer = setTimeout(() => {timeout = true; void reader.cancel().catch(() => {});}, 8000);
  try {
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      size += value.length;
      if (size > limit) {
        void reader.cancel().catch(() => {});
        throw new Error('too_large');
      }
      chunks.push(value);
    }
    if (timeout) throw new Error('invalid_input');
    const result: unknown = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(Buffer.concat(chunks)));
    if (!result || typeof result !== 'object' || Array.isArray(result)) throw new Error('invalid_input');
    return result as Record<string, unknown>;
  } finally {
    clearTimeout(timer);
    reader.releaseLock();
  }
}

async function workspace(request: NextRequest, {params}: {params: Promise<{workspace: string[]}>}) {
  const path = (await params).workspace.join('/');
  const method = request.method;
  const allowHistoryQuery = method === 'GET' && path === 'history';
  const allowPulseQuery = method === 'GET' && path === 'pulse';
  let forwardSearch = '';
  if (request.nextUrl.search) {
    if (!allowHistoryQuery && !allowPulseQuery) return fail(404, 'not_found');
    const allowedKeys = allowPulseQuery ? pulseQueryKeys : historyQueryKeys;
    const clean = new URLSearchParams();
    for (const [k, v] of request.nextUrl.searchParams.entries()) {
      if (!allowedKeys.has(k) || v.length > 120) return fail(400, 'invalid_input');
      clean.set(k, v);
    }
    const qs = clean.toString();
    if (qs) forwardSearch = `?${qs}`;
  }
  if (!isLocalCatalogRequest(request.headers) || !routes[method]?.test(path)) return fail(404, 'not_found');
  if (method !== 'GET' && request.headers.get('origin') !== `http://${request.headers.get('host')}`) return fail(403, 'forbidden');
  const port = process.env.HISSIYAT_LOCAL_RESEARCH_PORT ?? process.env.HISSIYAT_LOCAL_ANALYSIS_PORT ?? '8000';
  if (!/^[1-9][0-9]{0,4}$/.test(port) || Number(port) > 65535) return fail(503, 'backend_unavailable');
  const localApi = `http://127.0.0.1:${port}/api/v1/local`;
  // Browsers share host cookies across ports. Keep the default workspace's
  // existing cookie intact when the launcher opens a separate port pair.
  const webPort = request.headers.get('host')?.split(':')[1];
  const sessionCookie = webPort && webPort !== '3084' ? `hissiyat_research_session_${webPort}` : 'hissiyat_research_session';
  const incoming = request.cookies.get(sessionCookie)?.value;
  const headers: Record<string, string> = {'X-Hissiyat-Local-Research': '1'};
  if (incoming && new RegExp(`^${id}$`).test(incoming)) headers[sessionHeader] = incoming;
  const owner = request.cookies.get(ownerCookie)?.value;
  const isSave = method === 'POST' && path.endsWith('/save');
  // Bind simultaneous first saves to the same owner. Subsequent saves use
  // the dedicated cookie, which survives the volatile workspace session.
  const historyToken = owner && ownerPattern.test(owner) ? owner : isSave && headers[sessionHeader]
    ? createHash('sha256').update('hissiyat-history-v1:' + headers[sessionHeader]).digest('hex') : null;
  if (historyToken) headers['X-Hissiyat-History-Owner'] = historyToken;
  let body;
  try {
    if (method === 'PATCH' || (method === 'POST' && !path.endsWith('/cancel') && !path.endsWith('/series-interpretation') && !path.endsWith('/geo-map'))) {
      const bodyLimit = path === 'runs/text-lab' ? 7_300_000 : (path === 'runs' || path.endsWith('/text-preview') ? 964 * 1024 : (path === 'translate-excerpts' || path === 'pulse/annual-brief') ? 16 * 1024 : 4096);
      body = await readBody(request, bodyLimit);
      headers['Content-Type'] = 'application/json';
    } else if (method === 'POST' && path === 'geo-map') {
      body = await readBody(request, 2048);
      headers['Content-Type'] = 'application/json';
    }
    if (method === 'PATCH' && body?.scope && typeof body.scope === 'object' && 'source' in body.scope) {
      const scope = body.scope;
      if (scope.source === 'explore') body.scope = exploreScope(scope);
      if (scope.source === 'wiki_explore' && 'explore' in scope) body.scope = {...scope, explore: exploreScope(scope.explore)};
    }
    if (path === 'runs' && method === 'POST') {
      if (!body || Object.keys(body).some(key => !['draft_id', 'version', 'permission', 'csv_base64', 'url', 'text_base64',
        'mapping_confirmed', 'allow_unlabelled_geography', 'reference_kind', 'csv_scope'].includes(key))) return fail(400, 'invalid_input');
      if (body.permission !== true) return fail(400, 'permission_required');
      if (!Object.hasOwn(body, 'text_base64') && Buffer.byteLength(JSON.stringify(body)) > 400 * 1024) return fail(413, 'too_large');
      const {url, csv_base64, allow_unlabelled_geography, reference_kind, csv_scope, ...submission} = body;
      if (allow_unlabelled_geography !== undefined && allow_unlabelled_geography !== true
          || reference_kind !== undefined && reference_kind !== 'original' && reference_kind !== 'reconstructed') return fail(400, 'invalid_input');
      if (csv_scope !== undefined) {
        if (!isCsvScope(csv_scope) || typeof csv_base64 !== 'string' || [url, allow_unlabelled_geography, reference_kind,
          submission.text_base64].some(value => value !== undefined)) return fail(400, 'invalid_input');
        body = {...submission, csv: parseCsvStudy(csv_base64, csv_scope, sha)};
      } else if (typeof csv_base64 === 'string' && typeof url === 'string' && !Object.hasOwn(submission, 'text_base64')) {
        body = {...submission, csv: parseCsvStudy(csv_base64, url, sha, {
          allowUnlabelledGeography: allow_unlabelled_geography === true, referenceKind: reference_kind,
        })};
      } else if ([url, csv_base64, allow_unlabelled_geography, reference_kind].some(value => value !== undefined)) return fail(400, 'invalid_input');
    }
  } catch (error) {
    const code = error instanceof TrendsCsvError ? `csv_${error.code}`
      : error instanceof Error && error.message === 'csv_scope_mismatch' ? 'csv_scope_mismatch'
      : error instanceof Error && error.message === 'too_large' ? 'too_large'
      : error instanceof Error && error.message === 'file' ? 'csv_file' : 'invalid_input';
    return fail(code === 'too_large' ? 413 : 400, code);
  }
  let capabilities: Response;
  try {
    capabilities = await fetch(`${localApi}/workspace/capabilities`, {
      headers: {'X-Hissiyat-Local-Research': '1'}, cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(5000),
    });
  } catch (error) {
    return classifyProxyFetchError(error);
  }
  if (!capabilities.ok) {
    if (capabilities.status === 504) return fail(504, 'upstream_timeout');
    if (capabilities.status >= 500) return fail(502, 'upstream_error');
    return fail(503, 'workspace_version_mismatch');
  }
  const workspace = await capabilities.json().catch(() => null);
  if (workspace?.workspace_protocol !== workspaceProtocol || !new RegExp(`^${id}$`).test(workspace.workspace_instance)) {
    return fail(503, 'workspace_version_mismatch');
  }
  if (path === 'capabilities') return NextResponse.json({
    minilm_configured: workspace.minilm_configured === true,
    durable_history_configured: workspace.durable_history_configured === true,
    trends_api_configured: workspace.trends_api_configured === true,
    gemini_api_configured: workspace.gemini_api_configured === true,
    gemini_model: typeof workspace.gemini_model === 'string' ? workspace.gemini_model : 'gemini-2.5-flash',
    nlp: workspace.nlp && typeof workspace.nlp === 'object' ? workspace.nlp : null,
    workspace_protocol: workspaceProtocol, workspace_proxy_protocol: workspaceProtocol,
    workspace_instance: workspace.workspace_instance,
  }, {headers: noStore});
  try {
    if (path.endsWith('/interpretation')) {
      if (!body || !/^[a-f0-9]{32}$/.test(String(body.package_id)) || (body.language !== 'en' && body.language !== 'tr')) return fail(400, 'invalid_input');
      const capability = await fetch(`${localApi}/interpretation/status`, {
        method: 'HEAD', headers: {'X-Hissiyat-Local-Research': '1'}, cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(3500),
      });
      if (!capability.ok || capability.headers.get('X-Hissiyat-Interpretation-Version') !== interpretationVersion) return fail(503, 'setup_required');
    }
    const upstream = await fetch(`${localApi}/workspace/${path}${forwardSearch}`, {
      method, headers, body: body ? JSON.stringify(body) : undefined, cache: 'no-store', redirect: 'error',
      signal: AbortSignal.timeout(path.endsWith('/interpretation') || path.endsWith('/series-interpretation') ? 160000
        : path === 'runs/compare-live' ? 125000
        : path === 'runs/unified-360' ? 75000
        : path === 'runs/text-lab' || path === 'pulse/stream' || (path === 'runs' && method === 'POST') ? 64000
        : path === 'pulse/explain' ? 50000
        : path === 'pulse' ? 35000
        : path === 'pulse/annual-brief' || path === 'translate-excerpts' ? 30000
        : path === 'geo-map' || path.endsWith('/geo-map') ? 32000
        : path.endsWith('/explain-date') || path.endsWith('/ai-brief') || path.endsWith('/discourse-brief') || path.endsWith('/text-brief') || path.endsWith('/compare-brief') ? 50000
        : path.endsWith('/wiki-preview') ? 52000 : path.endsWith('/text-preview') ? 20000 : 12000),
    });
    const value = await upstream.json().catch(() => undefined);
    if (value === undefined) {
      return fail(upstream.status === 504 ? 504 : 502, upstream.status === 504 ? 'upstream_timeout' : 'upstream_error');
    }
    let output = value;
    if (upstream.ok && path.endsWith('/interpretation')) {
      const robustness = path.match(new RegExp(`^runs/(${id})/insights/(${id})/robustness/interpretation$`));
      if (robustness) {
        const plan = projectRobustnessPlan(value, robustness[1], robustness[2]);
        if (!plan || body?.package_id !== robustness[2]) return fail(422, 'invalid_model_output');
        return NextResponse.json(plan, {headers: noStore});
      }
      const insight = path.match(new RegExp(`^runs/(${id})/insights/(${id})/interpretation$`));
      if (insight) {
        const plan = projectInsightPlan(value, insight[1], insight[2], String(body?.language));
        if (!plan || body?.package_id !== insight[2]) return fail(422, 'invalid_model_output');
        return NextResponse.json(plan, {headers: noStore});
      }
      const evidence = projectEvidencePackage(value?.evidence_package);
      const language = body?.language;
      const interpretation = evidence && evidence.package_id === body?.package_id && (language === 'tr' || language === 'en')
        && projectAIInterpretation(value, evidence, language);
      if (!interpretation) return fail(422, 'invalid_model_output');
      output = {...interpretation, evidence_package: evidence};
    }
    const response = NextResponse.json(output, {status: upstream.status, headers: noStore});
    if (upstream.ok && isSave && historyToken) {
      response.cookies.set(ownerCookie, historyToken, {httpOnly: true, sameSite: 'strict', path: '/', maxAge: 31 * 86400});
    }
    const token = upstream.headers.get(sessionHeader);
    if (upstream.status === 201 && sessionCreatePaths.has(path) && token && token !== incoming && new RegExp(`^${id}$`).test(token)) {
      response.cookies.set(sessionCookie, token, {httpOnly: true, sameSite: 'strict', path: '/', maxAge: 86400});
    }
    return response;
  } catch (error) {
    return classifyProxyFetchError(error);
  }
}

export const GET = workspace;
export const POST = workspace;
export const PATCH = workspace;
export const DELETE = workspace;
