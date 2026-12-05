import { createApiClient } from '@rekebo/api-client';
import type { Metadata } from 'next';
import { getLocale, getTranslations } from 'next-intl/server';
import { notFound } from 'next/navigation';
import { cache } from 'react';
import { DukaView } from '@/features/duka/duka-view';
import { buildJsonLd, buildMetadata, jsonLdString } from '@/features/duka/meta';
import { apiBaseUrl, siteUrl } from '@/lib/env';

type Params = Promise<{ slug: string }>;

/** One request per render (metadata + page share it); the API caches for ~30 s, Next for 60 s. */
const loadBusiness = cache(async (slug: string, lang: string) => {
  const client = createApiClient({
    baseUrl: apiBaseUrl(),
    clientId: 'web-ssr/0.1.0',
    fetch: ((req: Request) => fetch(req, { next: { revalidate: 60 } } as RequestInit)) as typeof fetch,
  });
  const res = await client.GET('/v1/public/businesses/{slug}', { params: { path: { slug }, query: { lang: lang as 'rw' } } });
  if (res.response.status === 404) return null;
  if (!res.data) throw new Error(`public business fetch failed: ${res.response.status}`);
  return res.data;
});

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { slug } = await params;
  const biz = await loadBusiness(slug, await getLocale());
  if (!biz) return { title: 'Rekebo', robots: { index: false } };
  return buildMetadata(biz, siteUrl());
}

export default async function DukaPage({ params }: { params: Params }) {
  const { slug } = await params;
  const locale = await getLocale();
  const biz = await loadBusiness(slug.toLowerCase(), locale);
  if (!biz) notFound();
  const t = await getTranslations();
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(buildJsonLd(biz, siteUrl())) }} />
      <DukaView biz={biz} t={(k, v) => t(k, v)} locale={locale} now={new Date()} />
    </>
  );
}
