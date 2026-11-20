import {isResearchEnabled} from '@/lib/topic-research';
import {interpretationVersion} from '@/lib/research-interpretation';

function reply(status: string, code = 200) {
  return Response.json({status}, {status: code, headers: {'Cache-Control': 'no-store'}});
}

export async function GET(request: Request) {
  const {headers} = request;
  if (!isResearchEnabled(process.env.NODE_ENV, process.env.HISSIYAT_LOCAL_RESEARCH) ||
      !/^127\.0\.0\.1(?::[0-9]{1,5})?$/.test(headers.get('host') ?? '') || new URL(request.url).search ||
      headers.has('sec-fetch-site') && headers.get('sec-fetch-site') !== 'same-origin') return reply('disabled', 404);
  const port = process.env.HISSIYAT_LOCAL_RESEARCH_PORT ?? process.env.HISSIYAT_LOCAL_ANALYSIS_PORT ?? '8000';
  if (!/^[1-9][0-9]{0,4}$/.test(port) || Number(port) > 65535) return reply('backend_unavailable');
  try {
    const response = await fetch(`http://127.0.0.1:${port}/api/v1/local/interpretation/status`, {
      headers: {'X-Hissiyat-Local-Research': '1'}, cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(5000),
    });
    if (response.status === 404) return reply('setup_required');
    if (response.ok) {
      const {status, prompt_version} = await response.json();
      if (prompt_version !== interpretationVersion) return reply('setup_required');
      if (status === 'ready' || status === 'model_disabled' || status === 'model_unavailable' || status === 'model_mismatch') {
        return Response.json({status, prompt_version}, {headers: {'Cache-Control': 'no-store'}});
      }
    }
  } catch { /* Keep network details on the local server. */ }
  return reply('backend_unavailable');
}
