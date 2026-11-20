import {getResearchCatalog} from '@/lib/research-catalog-server';

export async function GET(request: Request) {
  if (new URL(request.url).search) return Response.json({code: 'invalid_input'}, {status: 400, headers: {'Cache-Control': 'no-store'}});
  return Response.json(await getResearchCatalog(request.headers), {headers: {'Cache-Control': 'no-store'}});
}
