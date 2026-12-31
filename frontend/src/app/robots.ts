import type { MetadataRoute } from 'next';

import { siteUrl } from '@/lib/env';
import { DISALLOWED } from '@/lib/indexing';

export const dynamic = 'force-dynamic';

export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: '*', allow: '/', disallow: DISALLOWED },
    sitemap: `${siteUrl()}/sitemap.xml`,
  };
}
