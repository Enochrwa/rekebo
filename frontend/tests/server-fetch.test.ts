import { afterEach, describe, expect, it, vi } from 'vitest';

import { serverFetch } from '@/lib/server-fetch';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe('serverFetch', () => {
  const sent = async () => {
    const spy = vi.fn(async (_request: Request) => new Response('ok'));
    vi.stubGlobal('fetch', spy);
    await serverFetch(new Request('http://api.test/v1/x'));
    return spy.mock.calls[0]![0].headers.get('x-internal-token');
  };

  it('identifies the web server when a token is configured', async () => {
    vi.stubEnv('INTERNAL_API_TOKEN', 'k'.repeat(32));
    expect(await sent()).toBe('k'.repeat(32));
  });

  it('sends nothing otherwise', async () => {
    vi.stubEnv('INTERNAL_API_TOKEN', '');
    expect(await sent()).toBeNull();
  });
});
