import { NextResponse, type NextRequest } from 'next/server';

import { buildCsp } from '@/lib/csp';
import { publicApiUrl, siteUrl } from '@/lib/env';
import { LOCALE_HEADER, parseLocalised } from '@/lib/locale-routes';

/** Gives each page request a fresh nonce; Next puts it on the scripts it renders. */
export function proxy(request: NextRequest): NextResponse {
  const nonce = btoa(crypto.randomUUID());
  const policy = buildCsp({
    nonce,
    apiUrl: publicApiUrl(),
    extraConnect: process.env['CSP_CONNECT_SRC'],
    mapStyleUrl: process.env.NEXT_PUBLIC_MAP_STYLE_URL,
    development: process.env.NODE_ENV !== 'production',
    https: siteUrl().startsWith('https://'),
  });
  // CSP_REPORT_ONLY=true watches for violations without blocking, for a cautious first rollout.
  const header =
    process.env['CSP_REPORT_ONLY'] === 'true' ? 'Content-Security-Policy-Report-Only' : 'Content-Security-Policy';

  const headers = new Headers(request.headers);
  headers.set('x-nonce', nonce);
  headers.set(header, policy);
  // Only this function may set the language header; a visitor's own is dropped.
  headers.delete(LOCALE_HEADER);
  const localised = parseLocalised(request.nextUrl.pathname);
  let response: NextResponse;
  if (localised) {
    headers.set(LOCALE_HEADER, localised.locale);
    const url = request.nextUrl.clone();
    url.pathname = localised.path;
    response = NextResponse.rewrite(url, { request: { headers } });
  } else {
    response = NextResponse.next({ request: { headers } });
  }
  response.headers.set(header, policy);
  return response;
}

export const config = {
  // Static files need no policy of their own.
  matcher: ['/((?!_next/static|_next/image|favicon.ico).*)'],
};
