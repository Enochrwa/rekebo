/**
 * Links that open the app: `rekebo://…` and the verified https paths on rekebo.com
 * (/p, /t, /s, /find — see app.json). A bare shop slug (`rekebo.com/akim`) cannot be matched by an
 * Android intent filter without capturing every site path, so it stays on the website.
 */
const CODE = /^[A-Za-z0-9_-]{4,64}$/;
const WEB_HOSTS = new Set(['rekebo.com', 'www.rekebo.com']);

export type DeepLink =
  | { kind: 'passport'; code: string }
  | { kind: 'technician'; code: string }
  | { kind: 'shared'; token: string }
  | { kind: 'find' }
  | { kind: 'other'; path: string };

interface Parsed { web: boolean; segments: string[] }

function parse(raw: string): Parsed | null {
  const m = /^([a-z][a-z0-9+.-]*):\/\/([^/?#]*)([^?#]*)/i.exec(raw.trim());
  if (m) {
    const scheme = (m[1] ?? '').toLowerCase();
    const host = (m[2] ?? '').toLowerCase();
    const rest = (m[3] ?? '').split('/').filter(Boolean);
    if (scheme === 'https') return WEB_HOSTS.has(host) ? { web: true, segments: rest } : null;
    if (scheme === 'rekebo') return { web: false, segments: [host, ...rest].filter(Boolean) };
    return null;
  }
  if (raw.startsWith('/')) return { web: false, segments: raw.split(/[?#]/)[0]!.split('/').filter(Boolean) };
  return null;
}

export function parseDeepLink(raw: string): DeepLink | null {
  const p = parse(raw);
  if (!p) return null;
  const [first, second] = p.segments;
  if (first === 'p' && second && CODE.test(second)) return { kind: 'passport', code: second };
  if (first === 't' && second && CODE.test(second)) return { kind: 'technician', code: second };
  // On the website /s/{token} is a share link; inside the app `s/{slug}` is a shop page.
  if (p.web && first === 's' && second && CODE.test(second)) return { kind: 'shared', token: second };
  if (first === 'find' && p.segments.length === 1) return { kind: 'find' };
  return { kind: 'other', path: p.web ? '/' : `/${p.segments.join('/')}` };
}

/** Maps an incoming URL to the in-app route; used by `app/+native-intent.ts`. */
export function rewriteIncoming(raw: string): string {
  const link = parseDeepLink(raw);
  if (!link) return '/';
  switch (link.kind) {
    case 'passport': return `/p/${link.code}`;
    case 'technician': return `/t/${link.code}`;
    case 'shared': return `/shared/${link.token}`;
    case 'find': return '/find';
    case 'other': return link.path;
  }
}
