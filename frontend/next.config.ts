import createNextIntlPlugin from 'next-intl/plugin';
import type { NextConfig } from 'next';

const withNextIntl = createNextIntlPlugin('./src/i18n/request.ts');

const root = process.env['REKEBO_ROOT_DOMAIN'] ?? '';
const shopHost = {
  type: 'host' as const,
  value: `(?<shop>(?!www\\.|api\\.)[a-z0-9-]+)\\.${root.replaceAll('.', '\\.')}`,
};

const config: NextConfig = {
  output: 'standalone', // Docker image for Rwanda hosting (ADR-0004)
  poweredByHeader: false,
  transpilePackages: ['@rekebo/api-client', '@rekebo/design-tokens', '@rekebo/i18n', '@rekebo/validators'],
  // Premium shop addresses: {slug}.<root> shows that shop's page; every other path goes back to
  // the main site, so sign-in cookies and printed links stay on one origin (ADR-0032).
  async rewrites() {
    return root ? { beforeFiles: [{ source: '/', has: [shopHost], destination: '/:shop' }], afterFiles: [], fallback: [] } : { beforeFiles: [], afterFiles: [], fallback: [] };
  },
  async redirects() {
    return root
      ? [{ source: '/:path((?!_next/|favicon).+)', has: [shopHost], destination: `https://${root}/:path`, permanent: false }]
      : [];
  },
  async headers() {
    return [
      {
        source: '/:path*',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'Permissions-Policy', value: 'camera=(self), geolocation=(self), microphone=(self)' },
          // Content-Security-Policy is set per request, with a nonce, in src/proxy.ts.
        ],
      },
    ];
  },
};

export default withNextIntl(config);
