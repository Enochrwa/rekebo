/**
 * Content-Security-Policy for every page (S25-04).
 *
 * Scripts need the request's nonce; `strict-dynamic` lets those scripts load Next's chunks.
 * Styles allow inline because server-rendered `style` attributes cannot carry a nonce.
 * Images and audio may come from any HTTPS host: they cannot run code, and media lives on a CDN
 * whose address is the API's to choose.
 */

export interface CspOptions {
  nonce: string;
  apiUrl: string;
  /** Extra origins the browser may call, space or comma separated (storage, error reporting). */
  extraConnect?: string | undefined;
  mapStyleUrl?: string | undefined;
  development?: boolean;
  https?: boolean;
}

const origin = (url: string | undefined): string | null => {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    // A wildcard host such as https://*.example.com survives URL parsing unchanged.
    return ['http:', 'https:', 'ws:', 'wss:'].includes(parsed.protocol) ? parsed.origin : null;
  } catch {
    return null;
  }
};

export function buildCsp({ nonce, apiUrl, extraConnect, mapStyleUrl, development, https }: CspOptions): string {
  const api = origin(apiUrl);
  const extra = (extraConnect ?? '').split(/[\s,]+/).map(origin);
  const unique = (values: (string | null | false | undefined)[]) =>
    [...new Set(values.filter((v): v is string => Boolean(v)))].join(' ');

  const directives: [string, string][] = [
    ['default-src', "'self'"],
    ['script-src', unique(["'self'", `'nonce-${nonce}'`, "'strict-dynamic'", development && "'unsafe-eval'"])],
    ['style-src', "'self' 'unsafe-inline'"],
    ['img-src', unique(["'self'", 'data:', 'blob:', 'https:', api])],
    ['media-src', unique(["'self'", 'blob:', 'https:', api])],
    ['font-src', "'self' data:"],
    [
      'connect-src',
      unique([
        "'self'",
        api,
        // Direct uploads go to presigned object-storage addresses.
        'https://*.r2.cloudflarestorage.com',
        'https://tile.openstreetmap.org',
        origin(mapStyleUrl),
        ...extra,
        development && 'ws:',
      ]),
    ],
    ['worker-src', "'self' blob:"],
    ['object-src', "'none'"],
    ['base-uri', "'self'"],
    ['form-action', "'self'"],
    ['frame-ancestors', "'none'"],
  ];
  const policy = directives.map(([name, value]) => `${name} ${value}`);
  if (https) policy.push('upgrade-insecure-requests');
  return policy.join('; ');
}
