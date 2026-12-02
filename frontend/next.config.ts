import createNextIntlPlugin from 'next-intl/plugin';
import type { NextConfig } from 'next';

const withNextIntl = createNextIntlPlugin('./src/i18n/request.ts');

const config: NextConfig = {
  output: 'standalone', // Docker image for Rwanda hosting (ADR-0004)
  poweredByHeader: false,
  transpilePackages: ['@rekebo/api-client', '@rekebo/design-tokens', '@rekebo/i18n', '@rekebo/validators'],
  async headers() {
    return [
      {
        source: '/:path*',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'Permissions-Policy', value: 'camera=(self), geolocation=(self), microphone=()' },
          // Nonce-based CSP is added in S11 (security hardening).
        ],
      },
    ];
  },
};

export default withNextIntl(config);
