import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createAuthManager, ApiError, NetworkError, type TokenStorage } from './index.ts';

const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json', ...headers },
  });

const user = {
  id: 'u1', display_name: null, lang: 'rw', country_code: 'RW', status: 'active',
  identifiers: [], roles: [], pending_consents: [],
};
const tokens = (n: number, extra: Record<string, unknown> = {}) => ({
  access_token: `access-${n}`, token_type: 'Bearer', expires_in: 900, session_id: 's1',
  refresh_token: `rk1_${n}`, csrf_token: null, is_new_user: false, user, ...extra,
});

class MemoryStorage implements TokenStorage {
  value: string | null = null;
  async get() { return this.value; }
  async set(t: string) { this.value = t; }
  async clear() { this.value = null; }
}

type Handler = (req: Request) => Response | Promise<Response>;
function fakeApi(routes: Record<string, Handler>) {
  const calls: { path: string; req: Request; body: unknown }[] = [];
  const fetchFn = async (input: Request | string): Promise<Response> => {
    const req = input as Request;
    const path = new URL(req.url).pathname;
    const text = await req.clone().text();
    calls.push({ path, req, body: text ? JSON.parse(text) : undefined });
    const h = routes[`${req.method} ${path}`];
    if (!h) throw new Error(`unrouted ${req.method} ${path}`);
    return h(req);
  };
  return { fetchFn: fetchFn as typeof fetch, calls };
}

const base = { baseUrl: 'http://api.test', clientId: 'test/0', sleep: async () => {} };

test('mobile: verify stores the refresh token and exposes the user', async () => {
  const storage = new MemoryStorage();
  const api = fakeApi({ 'POST /v1/auth/otp/verify': () => json(tokens(1)) });
  const auth = createAuthManager({ ...base, mode: 'mobile', storage, fetch: api.fetchFn });
  await auth.verifyOtp({ phone: '0788123456', code: '123456', ageConfirmed: true });
  assert.equal(storage.value, 'rk1_1');
  assert.equal(auth.getState().status, 'authenticated');
  assert.equal(await auth.getAccessToken(), 'access-1');
});

test('mobile: restore refreshes from storage; no stored token means anonymous', async () => {
  const storage = new MemoryStorage();
  const api = fakeApi({ 'POST /v1/auth/refresh': () => json(tokens(2)) });
  const auth = createAuthManager({ ...base, mode: 'mobile', storage, fetch: api.fetchFn });
  assert.equal((await auth.restore()).status, 'anonymous');
  assert.equal(api.calls.length, 0);
  storage.value = 'rk1_old';
  assert.equal((await auth.restore()).status, 'authenticated');
  assert.deepEqual(api.calls[0]!.body, { refresh_token: 'rk1_old' });
  assert.equal(storage.value, 'rk1_2'); // rotated token persisted
});

test('refresh is single-flight and proactive before expiry', async () => {
  let t = 0;
  let n = 1;
  const api = fakeApi({
    'POST /v1/auth/otp/verify': () => json(tokens(1)),
    'POST /v1/auth/refresh': () => json(tokens(++n)),
  });
  const auth = createAuthManager({ ...base, mode: 'mobile', storage: new MemoryStorage(), fetch: api.fetchFn, now: () => t });
  await auth.verifyOtp({ phone: '0788123456', code: '123456' });
  t = 880_000; // < 30 s left of 900 s
  const tokensSeen = await Promise.all([auth.getAccessToken(), auth.getAccessToken(), auth.getAccessToken()]);
  assert.deepEqual(tokensSeen, ['access-2', 'access-2', 'access-2']);
  assert.equal(api.calls.filter((c) => c.path === '/v1/auth/refresh').length, 1);
});

test('a 401 on a normal call refreshes once and retries transparently', async () => {
  let me = 0;
  const api = fakeApi({
    'POST /v1/auth/otp/verify': () => json(tokens(1)),
    'POST /v1/auth/refresh': () => json(tokens(2)),
    'GET /v1/me': (req) => {
      me++;
      return req.headers.get('authorization') === 'Bearer access-2'
        ? json(user)
        : json({ code: 'auth.token_expired' }, 401);
    },
  });
  const auth = createAuthManager({ ...base, mode: 'mobile', storage: new MemoryStorage(), fetch: api.fetchFn });
  await auth.verifyOtp({ phone: '0788123456', code: '123456' });
  const { data, response } = await auth.client.GET('/v1/me');
  assert.equal(response.status, 200);
  assert.equal(data?.id, 'u1');
  assert.equal(me, 2);
});

test('refresh rejected (revoked/reused) signs out and clears storage', async () => {
  const storage = new MemoryStorage();
  storage.value = 'rk1_old';
  const api = fakeApi({ 'POST /v1/auth/refresh': () => json({ code: 'auth.refresh_reused' }, 401) });
  const auth = createAuthManager({ ...base, mode: 'mobile', storage, fetch: api.fetchFn });
  assert.equal((await auth.restore()).status, 'anonymous');
  assert.equal(storage.value, null);
});

test('409 refresh_in_flight is retried, not treated as sign-out', async () => {
  let calls = 0;
  const api = fakeApi({
    'POST /v1/auth/refresh': () => (++calls < 3 ? json({ code: 'auth.refresh_in_flight' }, 409) : json(tokens(5))),
  });
  const storage = new MemoryStorage();
  storage.value = 'rk1_x';
  const auth = createAuthManager({ ...base, mode: 'mobile', storage, fetch: api.fetchFn });
  assert.equal((await auth.restore()).status, 'authenticated');
  assert.equal(calls, 3);
});

test('offline restore keeps the stored token and reports offline', async () => {
  const storage = new MemoryStorage();
  storage.value = 'rk1_x';
  const auth = createAuthManager({
    ...base, mode: 'mobile', storage,
    fetch: (async () => { throw new TypeError('fetch failed'); }) as typeof fetch,
  });
  const s = await auth.restore();
  assert.deepEqual([s.status, s.offline], ['anonymous', true]);
  assert.equal(storage.value, 'rk1_x'); // not wiped just because the network is down
});

test('web: restore uses the CSRF endpoint, sends the header, never stores a refresh token', async () => {
  const api = fakeApi({
    'GET /v1/auth/csrf': () => json({ csrf_token: 'csrf-1' }),
    'POST /v1/auth/refresh': () => json(tokens(2, { refresh_token: null, csrf_token: 'csrf-2' })),
    'POST /v1/auth/logout': () => new Response(null, { status: 204 }),
  });
  const auth = createAuthManager({ ...base, mode: 'web', fetch: api.fetchFn });
  assert.equal((await auth.restore()).status, 'authenticated');
  const refresh = api.calls.find((c) => c.path === '/v1/auth/refresh')!;
  assert.equal(refresh.req.headers.get('x-csrf-token'), 'csrf-1');
  assert.equal(refresh.req.credentials, 'include');
  await auth.logout();
  const logout = api.calls.find((c) => c.path === '/v1/auth/logout')!;
  assert.equal(logout.req.headers.get('x-csrf-token'), 'csrf-2');
  assert.equal(auth.getState().status, 'anonymous');
});

test('web: no CSRF cookie means anonymous without calling refresh', async () => {
  const api = fakeApi({ 'GET /v1/auth/csrf': () => json({ csrf_token: null }) });
  const auth = createAuthManager({ ...base, mode: 'web', fetch: api.fetchFn });
  assert.equal((await auth.restore()).status, 'anonymous');
  assert.equal(api.calls.length, 1);
});

test('API errors carry code, field errors and Retry-After', async () => {
  const api = fakeApi({
    'POST /v1/auth/otp/request': () =>
      json({ code: 'otp.too_soon', status: 429 }, 429, { 'retry-after': '17' }),
    'POST /v1/auth/otp/verify': () =>
      json({ code: 'validation.failed', errors: [{ field: 'phone', code: 'phone.invalid' }] }, 422),
  });
  const auth = createAuthManager({ ...base, mode: 'web', fetch: api.fetchFn });
  await assert.rejects(auth.requestOtp('0788123456'), (e: unknown) => {
    assert.ok(e instanceof ApiError);
    assert.deepEqual([e.status, e.code, e.retryAfter], [429, 'otp.too_soon', 17]);
    return true;
  });
  await assert.rejects(auth.verifyOtp({ phone: 'x', code: '123456' }), (e: unknown) => {
    assert.ok(e instanceof ApiError);
    assert.deepEqual(e.fieldErrors, [{ field: 'phone', code: 'phone.invalid' }]);
    return true;
  });
  const down = createAuthManager({ ...base, mode: 'web', fetch: (async () => { throw new TypeError('x'); }) as typeof fetch });
  await assert.rejects(down.requestOtp('0788123456'), NetworkError);
});

test('subscribers are notified on state changes', async () => {
  const api = fakeApi({ 'POST /v1/auth/otp/verify': () => json(tokens(1)) });
  const auth = createAuthManager({ ...base, mode: 'mobile', storage: new MemoryStorage(), fetch: api.fetchFn });
  let n = 0;
  const off = auth.subscribe(() => n++);
  await auth.verifyOtp({ phone: '0788123456', code: '123456' });
  off();
  await auth.logout().catch(() => {});
  assert.equal(n, 1);
});

import { messageFor } from './index.ts';
test('messageFor maps codes to i18n keys and never exposes server detail', () => {
  const e = (code: string, body = {}) => new ApiError(400, code, { code, detail: 'SECRET', ...body });
  assert.deepEqual(messageFor(e('otp.invalid', { attempts_remaining: 2 })), {
    key: 'auth.errors.otpInvalid',
    values: { remaining: 2 },
  });
  assert.equal(messageFor(e('otp.ip_limited')).key, 'auth.errors.limited');
  assert.equal(messageFor(e('validation.failed', { errors: [{ field: 'phone', code: 'x' }] })).key, 'auth.errors.phoneInvalid');
  assert.equal(messageFor(new NetworkError()).key, 'auth.errors.network');
  assert.equal(messageFor(new Error('x')).key, 'errors.generic');
  assert.equal(messageFor(e('brand.new.code')).key, 'errors.generic');
});
