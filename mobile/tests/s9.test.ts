import { ApiError, NetworkError } from '@rekebo/api-client';
import { parseDeepLink, rewriteIncoming } from '@/lib/deeplink';
import { backoffMs, Outbox, type OutboxDb } from '@/lib/outbox';
import { pathFromData, safePath } from '@/lib/push/paths';
import { compareVersions, isOlder } from '@/lib/semver';
import { normaliseCode, validCode } from '@/features/shop/TeamScreen';

/** A tiny in-memory stand-in for the few SQL statements the outbox issues. */
function fakeDb(): OutboxDb & { rows: Map<string, Record<string, unknown>> } {
  const rows = new Map<string, Record<string, unknown>>();
  const sorted = () => [...rows.values()].sort((a, b) => (a.created_at as number) - (b.created_at as number) || String(a.id).localeCompare(String(b.id)));
  return {
    rows,
    async execAsync() {},
    async runAsync(sql, p) {
      if (sql.startsWith('INSERT')) {
        const [id, kind, payload, key, at, status, created] = p;
        rows.set(String(id), { id, kind, payload, idempotency_key: key, attempts: 0, next_attempt_at: at, status, created_at: created, last_error: null });
      } else if (sql.startsWith("UPDATE outbox SET status = 'pending' WHERE status = 'sending'")) {
        rows.forEach((r) => { if (r.status === 'sending') r.status = 'pending'; });
      } else if (sql.startsWith("DELETE FROM outbox WHERE status = 'done'")) {
        rows.forEach((r, k) => { if (r.status === 'done') rows.delete(k); });
      } else if (sql.startsWith('DELETE FROM outbox WHERE id')) {
        rows.delete(String(p[0]));
      } else if (sql.startsWith("UPDATE outbox SET status = 'sending'")) {
        rows.get(String(p[0]))!.status = 'sending';
      } else if (sql.startsWith("UPDATE outbox SET status = 'failed', last_error = 'no_handler'")) {
        Object.assign(rows.get(String(p[0]))!, { status: 'failed', last_error: 'no_handler' });
      } else if (sql.startsWith('UPDATE outbox SET payload')) {
        rows.get(String(p[1]))!.payload = p[0];
      } else if (sql.startsWith("UPDATE outbox SET status = 'pending', attempts = 0")) {
        Object.assign(rows.get(String(p[1]))!, { status: 'pending', attempts: 0, next_attempt_at: p[0], last_error: null });
      } else if (sql.startsWith("UPDATE outbox SET status = 'pending', attempts = ?")) {
        Object.assign(rows.get(String(p[3]))!, { status: 'pending', attempts: p[0], next_attempt_at: p[1], last_error: p[2] });
      } else if (sql.startsWith("UPDATE outbox SET status = 'failed', attempts = ?")) {
        Object.assign(rows.get(String(p[2]))!, { status: 'failed', attempts: p[0], last_error: p[1] });
      } else throw new Error(`unexpected SQL: ${sql}`);
    },
    async getAllAsync<T>(sql: string, p: (string | number | null)[]) {
      const all = sorted();
      if (sql.includes("status != 'done'")) return all.filter((r) => r.status !== 'done') as T[];
      return all.filter((r) => r.status === 'pending' && (r.next_attempt_at as number) <= Number(p[0])).slice(0, 1) as T[];
    },
  };
}

function setup(handler: (payload: Record<string, unknown>, ctx: { key: string; save(p: Record<string, unknown>): Promise<void> }) => Promise<void>, online = true) {
  const db = fakeDb();
  let t = 1_000;
  const state = { online };
  const box = new Outbox({ db, handlers: { 'request.create': handler }, now: () => t, online: async () => state.online, newId: (() => { let n = 0; return () => `id${++n}`; })() });
  return { db, box, state, advance: (ms: number) => { t += ms; } };
}

describe('outbox', () => {
  it('sends a queued item once, with its own idempotency key, then forgets it', async () => {
    const keys: string[] = [];
    const { box } = setup(async (_p, ctx) => { keys.push(ctx.key); });
    await box.init();
    await box.enqueue('request.create', { a: 1 });
    expect(await box.count()).toBe(1);
    await box.flush();
    expect(keys).toEqual(['id1-k']);
    expect(await box.count()).toBe(0);
  });

  it('waits while offline without counting an attempt, then sends when back online', async () => {
    const send = jest.fn(async () => {});
    const { box, state, db } = setup(send, false);
    await box.init();
    await box.enqueue('request.create', {});
    await box.flush();
    expect(send).not.toHaveBeenCalled();
    expect(db.rows.get('id1')!.attempts).toBe(0);
    state.online = true;
    await box.flush();
    expect(send).toHaveBeenCalledTimes(1);
  });

  it('retries a lost connection with the SAME key and backs off', async () => {
    const keys: string[] = [];
    let fail = true;
    const { box, db, advance } = setup(async (_p, ctx) => { keys.push(ctx.key); if (fail) throw new NetworkError(); });
    await box.init();
    await box.enqueue('request.create', {});
    await box.flush();
    expect(db.rows.get('id1')).toMatchObject({ status: 'pending', attempts: 1, last_error: 'NetworkError' });
    await box.flush(); // not due yet
    expect(keys).toHaveLength(1);
    fail = false;
    advance(backoffMs(1));
    await box.flush();
    expect(keys).toEqual(['id1-k', 'id1-k']);
    expect(db.rows.size).toBe(0);
  });

  it('gives up at once on a refusal and keeps only the error code', async () => {
    const { box, db } = setup(async () => { throw new ApiError(422, 'requests.invalid', { detail: 'my private words' }); });
    await box.init();
    await box.enqueue('request.create', {});
    await box.flush();
    expect(db.rows.get('id1')).toMatchObject({ status: 'failed', attempts: 1, last_error: 'requests.invalid' });
    expect(JSON.stringify([...db.rows.values()])).not.toContain('private words');
  });

  it('stops retrying a server that keeps failing, and a manual retry starts over', async () => {
    const send = jest.fn(async () => { throw new ApiError(503, 'unavailable'); });
    const { box, db, advance } = setup(send);
    await box.init();
    await box.enqueue('request.create', {});
    for (let i = 0; i < 12; i++) { await box.flush(); advance(backoffMs(8)); }
    expect(send).toHaveBeenCalledTimes(8);
    expect(db.rows.get('id1')!.status).toBe('failed');
    await box.retry('id1');
    expect(send).toHaveBeenCalledTimes(9);
  });

  it('remembers progress, so a replay resumes after the photos already uploaded', async () => {
    const uploaded: string[] = [];
    let crash = true;
    const { box, advance } = setup(async (p, ctx) => {
      const photos = (p.photos as string[]) ?? [];
      const done = (p.done as string[]) ?? [];
      for (const uri of photos) {
        if (done.includes(uri)) continue;
        uploaded.push(uri);
        done.push(uri);
        await ctx.save({ ...p, done: [...done] });
        if (crash && done.length === 1) throw new NetworkError();
      }
    });
    await box.init();
    await box.enqueue('request.create', { photos: ['a', 'b'] });
    await box.flush();
    crash = false;
    advance(backoffMs(1));
    await box.flush();
    expect(uploaded).toEqual(['a', 'b']);
  });

  it('puts an item left "sending" by a killed app back in the queue, and discard removes it', async () => {
    const { box, db } = setup(async () => {});
    await box.init();
    await box.enqueue('request.create', {});
    db.rows.get('id1')!.status = 'sending';
    await box.init();
    expect(db.rows.get('id1')!.status).toBe('pending');
    await box.discard('id1');
    expect(await box.count()).toBe(0);
  });

  it('runs items oldest first, one at a time', async () => {
    const order: unknown[] = [];
    const { box, advance } = setup(async (p) => { order.push(p.n); });
    await box.init();
    await box.enqueue('request.create', { n: 1 });
    advance(10);
    await box.enqueue('request.create', { n: 2 });
    await Promise.all([box.flush(), box.flush()]);
    expect(order).toEqual([1, 2]);
  });

  it('doubles the wait up to a cap', () => {
    expect([1, 2, 3].map(backoffMs)).toEqual([5_000, 10_000, 20_000]);
    expect(backoffMs(30)).toBe(30 * 60_000);
  });
});

describe('version gate', () => {
  it('compares numerically, not as text', () => {
    expect(compareVersions('0.10.0', '0.9.9')).toBe(1);
    expect(compareVersions('1.2', '1.2.0')).toBe(0);
    expect(compareVersions('v1.0.0-beta.1', '1.0.1')).toBe(-1);
    expect(isOlder('0.1.0', '0.2.0')).toBe(true);
    expect(isOlder('0.2.0', null)).toBe(false);
    expect(isOlder('0.2.0', undefined)).toBe(false);
  });
});

describe('deep links', () => {
  it.each([
    ['https://rekebo.com/p/ABCDEFGH12', '/p/ABCDEFGH12'],
    ['https://rekebo.com/t/TECH12345', '/t/TECH12345'],
    ['https://rekebo.com/s/sharetoken123', '/shared/sharetoken123'],
    ['https://rekebo.com/find', '/find'],
    ['rekebo://find', '/find'],
    ['rekebo://p/ABCDEFGH12', '/p/ABCDEFGH12'],
    ['rekebo://s/akim-fix', '/s/akim-fix'],
  ])('%s opens %s', (url, route) => {
    expect(rewriteIncoming(url)).toBe(route);
  });

  it('sends anything unknown to the home screen, never to an attacker-chosen route', () => {
    expect(rewriteIncoming('https://evil.example/p/ABCDEFGH12')).toBe('/');
    expect(rewriteIncoming('javascript:alert(1)')).toBe('/');
    expect(rewriteIncoming('https://rekebo.com/admin')).toBe('/');
    expect(parseDeepLink('https://rekebo.com/p/../../x')).toEqual({ kind: 'other', path: '/' });
  });
});

describe('push routes', () => {
  it('opens only routes the app knows', () => {
    for (const ok of ['/notices', '/requests/abc123', '/messages/c1', '/repairs', '/dispute?id=d1', '/biz/b1/requests/r1', '/biz/b1/dispute?id=d1', '/biz/b1/messages/c1', '/privacy']) {
      expect(safePath(ok)).toBe(ok);
    }
    for (const bad of ['//evil.com', 'https://evil.com', '/requests/../admin', '/admin', '/dispute?id=1?x', '/dispute?id=<script>', '', 'requests', '/requests\\x', null, 42, `/requests/${'a'.repeat(80)}`]) {
      expect(safePath(bad)).toBeNull();
    }
  });
  it('reads the path from the notification data', () => {
    expect(pathFromData({ kind: 'quote.received', path: '/requests/r1' })).toBe('/requests/r1');
    expect(pathFromData({ path: '/nope' })).toBeNull();
    expect(pathFromData(undefined)).toBeNull();
  });
});

describe('team endorsement codes', () => {
  it('normalises and bounds the code', () => {
    expect(normaliseCode(' ab12-cd34 ef ')).toBe('AB12CD34EF');
    expect(validCode('ab12-cd34')).toBe(true);
    expect(validCode('short')).toBe(false);
    expect(validCode('x'.repeat(25))).toBe(false);
  });
});
