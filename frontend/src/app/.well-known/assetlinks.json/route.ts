import { assetLinks } from '@/lib/assetlinks';

export const dynamic = 'force-dynamic';

export function GET() {
  const body = assetLinks();
  return Response.json(body, {
    headers: { 'Cache-Control': body.length ? 'public, max-age=3600' : 'public, max-age=60' },
  });
}
