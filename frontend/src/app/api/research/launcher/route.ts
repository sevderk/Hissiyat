import {NextResponse} from 'next/server';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';

const headers = {'Cache-Control': 'no-store'};

function localPort(value?: string) {
  if (!value || !/^[1-9][0-9]{3,4}$/.test(value)) return null;
  const port = Number(value);
  return port >= 1024 && port <= 65535 ? port : null;
}

/**
 * The launcher checks the web listener before restarting FastAPI. This route
 * reports only the existing loopback proxy configuration and never contacts it.
 */
export function GET(request: Request) {
  if (!isLocalCatalogRequest(request.headers) || process.env.HISSIYAT_WORKSPACE_DEV !== '1' || new URL(request.url).search) {
    return NextResponse.json({code: 'not_found'}, {status: 404, headers});
  }
  const version = process.env.HISSIYAT_WORKSPACE_BUILD_VERSION;
  const webPort = localPort(process.env.HISSIYAT_WORKSPACE_WEB_PORT);
  const apiPort = localPort(process.env.HISSIYAT_LOCAL_RESEARCH_PORT);
  if (!version || !/^v\d+$/.test(version) || !webPort || !apiPort || webPort === apiPort
      || request.headers.get('host') !== `127.0.0.1:${webPort}`) {
    return NextResponse.json({code: 'workspace_version_mismatch'}, {status: 503, headers});
  }
  return NextResponse.json({
    build_version: version,
    api_port: apiPort,
    web_port: webPort,
    civil_archive_configured: Boolean(process.env.HISSIYAT_CIVIL_AGGREGATE_FILE),
  }, {headers});
}
