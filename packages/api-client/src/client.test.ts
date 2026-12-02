import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createApiClient } from './index.ts';

test('adds client, locale, auth and idempotency headers', async () => {
  let seen: Request | undefined;
  const api = createApiClient({
    baseUrl: 'http://api.test',
    clientId: 'web/0.1.0',
    getAccessToken: () => 'tok',
    getLocale: () => 'rw',
    fetch: async (input) => {
      seen = input as Request;
      return new Response(JSON.stringify({ status: 'ok', version: '0.1.0' }), {
        headers: { 'content-type': 'application/json' },
      });
    },
  });
  const { data } = await api.GET('/v1/meta/health');
  assert.equal(data?.status, 'ok');
  assert.equal(seen?.headers.get('x-client'), 'web/0.1.0');
  assert.equal(seen?.headers.get('accept-language'), 'rw');
  assert.equal(seen?.headers.get('authorization'), 'Bearer tok');
  assert.equal(seen?.headers.has('idempotency-key'), false); // GET only
});
