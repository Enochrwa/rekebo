import { createApiClient } from '@rekebo/api-client';
import type { MetadataRoute } from 'next';

import { apiBaseUrl, siteUrl } from '@/lib/env';
import { alternatesFor, LOCALISED_PATHS } from '@/lib/locale-routes';
import { serverFetch } from '@/lib/server-fetch';

export const dynamic = 'force-dynamic';

/** One file holds 50,000 addresses; split it (`generateSitemaps`) well before that. */
const MAX_PAGES = 45;

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const site = siteUrl();
  const pages: MetadataRoute.Sitemap = LOCALISED_PATHS.map((path) => {
    const { canonical, languages } = alternatesFor(site, path, null);
    return { url: canonical, alternates: { languages } };
  });
  const client = createApiClient({ baseUrl: apiBaseUrl(), clientId: 'web-ssr/0.1.0', fetch: serverFetch });
  let after: string | undefined;
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const result = await client.GET('/v1/public/sitemap/shops', {
      params: { query: after ? { after } : {} },
    });
    // An error must not read as "these shops are gone": fail, and the crawler tries again.
    if (!result.data) throw new Error(`sitemap fetch failed: ${result.response.status}`);
    pages.push(...result.data.items.map((s) => ({ url: `${site}/${s.slug}`, lastModified: s.updated_at })));
    after = result.data.next_after ?? undefined;
    if (!after) break;
  }
  return pages;
}
