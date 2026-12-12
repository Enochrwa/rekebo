import { createApiClient, type ApiClient } from '@rekebo/api-client';
import { publicApiUrl } from './env';

let cached: ApiClient | null = null;

/** Unauthenticated client for public endpoints (search, shop pages); no cookies are sent. */
export function publicClient(): ApiClient {
  cached ??= createApiClient({
    baseUrl: publicApiUrl(),
    clientId: `web/${process.env.NEXT_PUBLIC_APP_VERSION ?? '0.1.0'}`,
    getLocale: () => (typeof document === 'undefined' ? 'rw' : document.documentElement.lang || 'rw'),
  });
  return cached;
}

/** UI language → API `lang` query value. */
export const apiLang = (): 'rw' | 'en' | 'fr' => {
  const l = typeof document === 'undefined' ? 'rw' : document.documentElement.lang;
  return l === 'en' || l === 'fr' ? l : 'rw';
};
