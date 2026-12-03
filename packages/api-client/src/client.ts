import createClient, { type Middleware } from 'openapi-fetch';
import type { paths } from './schema.d.ts';

export interface ClientOptions {
  baseUrl: string;
  /** e.g. `mobile/1.4.0 (android 14)` or `web/1.0.0` — drives min-version enforcement. */
  clientId: string;
  getAccessToken?: () => string | null | Promise<string | null>;
  getLocale?: () => string;
  fetch?: typeof fetch;
  /** Web: `'include'` so the httpOnly refresh cookie travels to the API origin. */
  credentials?: RequestCredentials;
  /**
   * Called once when a non-auth request answers 401. Return a fresh access token to transparently
   * retry the request, or null to give up (the 401 is then returned to the caller).
   */
  onUnauthorized?: () => Promise<string | null>;
}

const newKey = (): string =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;

export function createApiClient(opts: ClientOptions) {
  const client = createClient<paths>({
    baseUrl: opts.baseUrl,
    ...(opts.fetch ? { fetch: opts.fetch } : {}),
    ...(opts.credentials ? { credentials: opts.credentials } : {}),
  });
  const send = opts.fetch ?? ((r: Request) => fetch(r));
  const pending = new Map<string, Request>();
  const middleware: Middleware = {
    async onRequest({ request, id }) {
      request.headers.set('X-Client', opts.clientId);
      const locale = opts.getLocale?.();
      if (locale) request.headers.set('Accept-Language', locale);
      // Auth endpoints authenticate with the refresh token/cookie, never the access token — and
      // asking for one here would recurse into the refresh that is calling us.
      if (!new URL(request.url).pathname.startsWith('/v1/auth/')) {
        const token = await opts.getAccessToken?.();
        if (token) request.headers.set('Authorization', `Bearer ${token}`);
      }
      // Every mutating call is idempotent; offline queues reuse the key they stored on first try.
      if (request.method === 'POST' && !request.headers.has('Idempotency-Key')) {
        request.headers.set('Idempotency-Key', newKey());
      }
      if (opts.onUnauthorized) pending.set(id, request.clone());
      return request;
    },
    async onResponse({ request, response, id }) {
      const original = pending.get(id);
      pending.delete(id);
      if (response.status !== 401 || !original || !opts.onUnauthorized) return undefined;
      if (new URL(request.url).pathname.startsWith('/v1/auth/')) return undefined;
      const token = await opts.onUnauthorized();
      if (!token) return undefined;
      original.headers.set('Authorization', `Bearer ${token}`);
      return send(original);
    },
    onError({ id }) {
      pending.delete(id);
      return undefined;
    },
  };
  client.use(middleware);
  return client;
}

/** RFC 9457 problem body as returned by the API; translate by `code`, never show `detail`. */
export interface Problem {
  type: string;
  title: string;
  status: number;
  code: string;
  request_id?: string;
  errors?: { field: string; code: string }[];
}

export type ApiClient = ReturnType<typeof createApiClient>;
