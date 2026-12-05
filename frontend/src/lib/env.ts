/** Public API base URL; server-side calls may use an internal URL. */
export function apiBaseUrl(env: Record<string, string | undefined> = process.env): string {
  return (env.API_INTERNAL_URL ?? env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');
}

/**
 * Browser-visible API origin. Must reference `process.env.NEXT_PUBLIC_API_URL` literally so Next.js
 * can inline it into client bundles (reading it via an `env` object would not be replaced).
 */
export function publicApiUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');
}

/** Only same-site relative paths may be used as a post-login redirect (no open redirects). */
export function safeNext(value: string | null | undefined, fallback = '/account'): string {
  if (!value || !value.startsWith('/') || value.startsWith('//') || value.includes('\\')) {
    return fallback;
  }
  return value;
}

/** Canonical public origin of the web app (links, Open Graph URLs). */
export function siteUrl(): string {
  return (process.env.NEXT_PUBLIC_SITE_URL ?? 'http://localhost:3000').replace(/\/$/, '');
}
