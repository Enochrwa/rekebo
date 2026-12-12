import type { AuthManager } from '@rekebo/api-client';
import { daysLeft, decideClaim, openClaims, type Claim } from '../src/lib/claims';

const claim = (id: string, expires: string): Claim => ({ id, business_id: `b-${id}`, business_name: id, business_slug: id, expires_at: expires, created_at: '2026-12-01T00:00:00Z' });
const now = new Date('2026-12-10T12:00:00Z');

function fakeAuth(post: jest.Mock): AuthManager {
  return { client: { POST: post } } as unknown as AuthManager;
}
const ok = (data: unknown, status = 200) => ({ data, response: new Response(null, { status }) });

test('open claims drop expired ones and sort by expiry', () => {
  const list = [claim('late', '2026-12-20T00:00:00Z'), claim('gone', '2026-12-09T00:00:00Z'), claim('soon', '2026-12-11T00:00:00Z')];
  expect(openClaims(list, now).map((c) => c.id)).toEqual(['soon', 'late']);
});

test('days left rounds up', () => {
  expect(daysLeft(claim('a', '2026-12-10T15:00:00Z'), now)).toBe(1);
  expect(daysLeft(claim('a', '2026-12-13T12:00:00Z'), now)).toBe(3);
  expect(daysLeft(claim('a', '2026-12-01T12:00:00Z'), now)).toBe(0);
});

test('accept posts to /accept and returns the business id', async () => {
  const post = jest.fn(async () => ok({ business_id: 'biz-1' }));
  await expect(decideClaim(fakeAuth(post), 'c1', 'accept')).resolves.toBe('biz-1');
  expect(post).toHaveBeenCalledWith('/v1/me/claims/{claim_id}/accept', { params: { path: { claim_id: 'c1' } } });
});

test('decline posts to /decline and returns null', async () => {
  const post = jest.fn(async () => ok(undefined, 204));
  await expect(decideClaim(fakeAuth(post), 'c1', 'decline')).resolves.toBeNull();
  expect(post).toHaveBeenCalledWith('/v1/me/claims/{claim_id}/decline', { params: { path: { claim_id: 'c1' } } });
});

test('an expired claim surfaces the API error', async () => {
  const post = jest.fn(async () => ({ error: { code: 'claim.expired' }, response: new Response(null, { status: 410 }) }));
  await expect(decideClaim(fakeAuth(post), 'c1', 'accept')).rejects.toMatchObject({ code: 'claim.expired' });
});
