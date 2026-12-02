/**
 * Typed Rekebo API client. `schema.d.ts` is GENERATED from backend/openapi/openapi.json —
 * never edit it by hand (`pnpm api:generate`). Hand-written fetch calls to Rekebo endpoints
 * are not allowed (docs/architecture/api-design.md).
 */
import createClient, { type Middleware } from 'openapi-fetch';
import type { paths } from './schema';

export type { paths, components } from './schema';

export interface ClientOptions {
  baseUrl: string;
  /** e.g. `mobile/1.4.0 (android 14)` or `web/1.0.0` — drives min-version enforcement. */
  clientId: string;
  getAccessToken?: () => string | null | Promise<string | null>;
  getLocale?: () => string;
  fetch?: typeof fetch;
}

const newKey = (): string =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;

export function createApiClient(opts: ClientOptions) {
  const client = createClient<paths>({ baseUrl: opts.baseUrl, fetch: opts.fetch });
  const middleware: Middleware = {
    async onRequest({ request }) {
      request.headers.set('X-Client', opts.clientId);
      const locale = opts.getLocale?.();
      if (locale) request.headers.set('Accept-Language', locale);
      const token = await opts.getAccessToken?.();
      if (token) request.headers.set('Authorization', `Bearer ${token}`);
      // Every mutating call is idempotent; offline queues reuse the key they stored on first try.
      if (request.method === 'POST' && !request.headers.has('Idempotency-Key')) {
        request.headers.set('Idempotency-Key', newKey());
      }
      return request;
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
