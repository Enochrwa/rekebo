import { describe, expect, it } from 'vitest';

import { buildCsp } from '@/lib/csp';

const base = { nonce: 'abc', apiUrl: 'https://api.rekebo.com/v1' };
const directive = (policy: string, name: string) => policy.split('; ').find((d) => d.startsWith(`${name} `)) ?? '';

describe('Content-Security-Policy', () => {
  it('only runs scripts that carry the nonce', () => {
    const script = directive(buildCsp(base), 'script-src');
    expect(script).toContain("'nonce-abc'");
    expect(script).not.toContain("'unsafe-inline'");
    expect(script).not.toContain("'unsafe-eval'");
  });

  it('lets the browser call the API, storage, map tiles and configured extras only', () => {
    const connect = directive(buildCsp({ ...base, extraConnect: 'https://o1.ingest.example/x, junk' }), 'connect-src');
    expect(connect).toContain('https://api.rekebo.com ');
    expect(connect).toContain('https://*.r2.cloudflarestorage.com');
    expect(connect).toContain('https://o1.ingest.example');
    expect(connect).not.toContain('junk');
    expect(connect).not.toContain('ws:');
  });

  it('refuses framing and plugins, and upgrades only on HTTPS', () => {
    expect(buildCsp(base)).toContain("frame-ancestors 'none'");
    expect(buildCsp(base)).toContain("object-src 'none'");
    expect(buildCsp(base)).not.toContain('upgrade-insecure-requests');
    expect(buildCsp({ ...base, https: true })).toContain('upgrade-insecure-requests');
  });
});
