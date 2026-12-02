/**
 * Framework-agnostic session manager shared by web and mobile (ADR-0006).
 *
 *  - access token lives in memory only;
 *  - mobile persists the opaque refresh token through a `TokenStorage` (SecureStore);
 *  - web never sees the refresh token (httpOnly cookie) and echoes a CSRF token instead;
 *  - refresh is single-flight, tolerates the server's 409 "in flight" answer, and a failed refresh
 *    signs the user out everywhere.
 */
import { createApiClient, type ApiClient, type ClientOptions } from './client.ts';
import type { components } from './schema.d.ts';

export type AuthTokens = components['schemas']['AuthTokensOut'];
export type Me = components['schemas']['MeOut'];
export type ConsentGrant = components['schemas']['ConsentGrantIn'];

export interface TokenStorage {
  get(): Promise<string | null>;
  set(token: string): Promise<void>;
  clear(): Promise<void>;
}

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous';
export interface AuthState {
  status: AuthStatus;
  user: Me | null;
  /** Set when the last restore failed only because the network was unreachable. */
  offline: boolean;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly body: Record<string, unknown>;
  readonly retryAfter: number | undefined;
  constructor(status: number, code: string, body: Record<string, unknown> = {}, retryAfter?: number) {
    super(`${status} ${code}`);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.body = body;
    this.retryAfter = retryAfter;
  }
  get fieldErrors(): { field: string; code: string }[] {
    const e = this.body['errors'];
    return Array.isArray(e) ? (e as { field: string; code: string }[]) : [];
  }
}

export class NetworkError extends Error {
  constructor(cause?: unknown) {
    super('network');
    this.name = 'NetworkError';
    this.cause = cause;
  }
}

export interface AuthManagerOptions extends Omit<ClientOptions, 'getAccessToken' | 'onUnauthorized' | 'credentials'> {
  mode: 'web' | 'mobile';
  /** Required for mobile. */
  storage?: TokenStorage;
  /** Refresh when the access token expires within this many ms. */
  refreshSkewMs?: number;
  now?: () => number;
  sleep?: (ms: number) => Promise<void>;
}

const sleepDefault = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

function toApiError(error: unknown, response: Response): ApiError {
  const body = (typeof error === 'object' && error !== null ? error : {}) as Record<string, unknown>;
  const code = typeof body['code'] === 'string' ? body['code'] : 'unknown';
  const ra = Number(response.headers.get('retry-after'));
  return new ApiError(response.status, code, body, Number.isFinite(ra) && ra > 0 ? ra : undefined);
}

export class AuthManager {
  readonly client: ApiClient;
  private state: AuthState = { status: 'loading', user: null, offline: false };
  private listeners = new Set<() => void>();
  private access: { token: string; expiresAt: number } | null = null;
  private refreshToken: string | null = null;
  private csrf: string | null = null;
  private inflight: Promise<boolean> | null = null;
  private readonly skew: number;
  private readonly now: () => number;
  private readonly sleep: (ms: number) => Promise<void>;

  private readonly opts: AuthManagerOptions;

  constructor(opts: AuthManagerOptions) {
    this.opts = opts;
    if (opts.mode === 'mobile' && !opts.storage) throw new Error('mobile mode needs a TokenStorage');
    this.skew = opts.refreshSkewMs ?? 30_000;
    this.now = opts.now ?? Date.now;
    this.sleep = opts.sleep ?? sleepDefault;
    this.client = createApiClient({
      ...opts,
      ...(opts.mode === 'web' ? { credentials: 'include' as const } : {}),
      getAccessToken: () => this.getAccessToken(),
      onUnauthorized: async () => ((await this.refresh()) ? (this.access?.token ?? null) : null),
    });
  }

  // ---- observable state (works with useSyncExternalStore) ----
  getState = (): AuthState => this.state;
  subscribe = (fn: () => void): (() => void) => {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  };
  private set(next: Partial<AuthState>): void {
    this.state = { ...this.state, ...next };
    this.listeners.forEach((l) => l());
  }

  // ---- token access for the API client ----
  async getAccessToken(): Promise<string | null> {
    if (!this.access) return null;
    if (this.access.expiresAt - this.now() <= this.skew) await this.refresh();
    return this.access?.token ?? null;
  }

  // ---- lifecycle ----
  /** Call once at startup. Resolves to the resulting state. */
  async restore(): Promise<AuthState> {
    try {
      if (this.opts.mode === 'mobile') {
        this.refreshToken = (await this.opts.storage?.get()) ?? null;
        if (!this.refreshToken) return this.signedOut();
      } else {
        const { data } = await this.call(() => this.client.GET('/v1/auth/csrf'));
        if (!data?.csrf_token) return this.signedOut();
        this.csrf = data.csrf_token;
      }
      await this.refresh();
    } catch (e) {
      if (e instanceof NetworkError) this.set({ status: 'anonymous', offline: true });
      else throw e;
    }
    return this.state;
  }

  async requestOtp(phone: string, channel: 'whatsapp' | 'sms' = 'whatsapp') {
    const { data } = await this.call(() =>
      this.client.POST('/v1/auth/otp/request', { body: { phone, channel, purpose: 'login' } }),
    );
    return data!;
  }

  async verifyOtp(input: {
    phone: string;
    code: string;
    deviceLabel?: string;
    consents?: ConsentGrant[];
    ageConfirmed?: boolean;
  }): Promise<AuthTokens> {
    const { data } = await this.call(() =>
      this.client.POST('/v1/auth/otp/verify', {
        body: {
          phone: input.phone,
          code: input.code,
          device_label: input.deviceLabel ?? null,
          consents: input.consents ?? [],
          age_confirmed: input.ageConfirmed ?? false,
        },
      }),
    );
    await this.adopt(data!);
    return data!;
  }

  /** Single-flight refresh. Resolves true when a fresh session is in place. */
  refresh(): Promise<boolean> {
    this.inflight ??= this.doRefresh().finally(() => {
      this.inflight = null;
    });
    return this.inflight;
  }

  private async doRefresh(): Promise<boolean> {
    for (let attempt = 0; attempt < 4; attempt++) {
      const web = this.opts.mode === 'web';
      let result;
      try {
        result = await this.client.POST('/v1/auth/refresh', {
          body: web ? undefined : { refresh_token: this.refreshToken },
          headers: web && this.csrf ? { 'X-CSRF-Token': this.csrf } : {},
        });
      } catch (e) {
        throw new NetworkError(e); // keep the session: we may simply be offline
      }
      if (result.response.ok && result.data) {
        await this.adopt(result.data);
        return true;
      }
      const err = toApiError(result.error, result.response);
      if (err.code === 'auth.refresh_in_flight') {
        await this.sleep(250 * (attempt + 1));
        continue;
      }
      if (result.response.status >= 500) throw err;
      await this.signedOut(); // 401/403: revoked, reused, expired or CSRF mismatch
      return false;
    }
    return false;
  }

  async logout(): Promise<void> {
    try {
      await this.client.POST('/v1/auth/logout', {
        body: this.opts.mode === 'mobile' ? { refresh_token: this.refreshToken } : undefined,
        headers: this.opts.mode === 'web' && this.csrf ? { 'X-CSRF-Token': this.csrf } : {},
      });
    } catch {
      /* offline: still sign out locally; the server session expires on its own */
    }
    await this.signedOut();
  }

  /** Replace the cached profile after PATCH /me or consent changes. */
  setUser(user: Me): void {
    this.set({ user });
  }

  // ---- internals ----
  private async adopt(tokens: AuthTokens): Promise<void> {
    this.access = { token: tokens.access_token, expiresAt: this.now() + tokens.expires_in * 1000 };
    if (this.opts.mode === 'mobile') {
      this.refreshToken = tokens.refresh_token ?? this.refreshToken;
      if (tokens.refresh_token) await this.opts.storage?.set(tokens.refresh_token);
    } else if (tokens.csrf_token) {
      this.csrf = tokens.csrf_token;
    }
    this.set({ status: 'authenticated', user: tokens.user, offline: false });
  }

  private async signedOut(): Promise<AuthState> {
    this.access = null;
    this.refreshToken = null;
    this.csrf = null;
    await this.opts.storage?.clear();
    this.set({ status: 'anonymous', user: null, offline: false });
    return this.state;
  }

  private async call<T extends { data?: unknown; error?: unknown; response: Response }>(
    fn: () => Promise<T>,
  ): Promise<T> {
    let result: T;
    try {
      result = await fn();
    } catch (e) {
      throw new NetworkError(e);
    }
    if (!result.response.ok) throw toApiError(result.error, result.response);
    return result;
  }
}

/** Turn an openapi-fetch result into its data, or throw `ApiError` / `NetworkError`-free ApiError. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (!result.response.ok) throw toApiError(result.error, result.response);
  return result.data as T;
}

export function createAuthManager(opts: AuthManagerOptions): AuthManager {
  return new AuthManager(opts);
}
