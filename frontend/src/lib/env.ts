/** Public API base URL; server-side calls may use an internal URL. */
export function apiBaseUrl(env: Record<string, string | undefined> = process.env): string {
  return (env.API_INTERNAL_URL ?? env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');
}
