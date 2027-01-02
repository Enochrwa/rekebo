import { createApiClient } from '@rekebo/api-client';
import { messages, resolveLocale, translate } from '@rekebo/i18n';
import type { GetServerSideProps } from 'next';
import Head from 'next/head';
import Link from 'next/link';
import type { PublicArrivals } from '@/features/arrivals/public-arrivals';
import type { PublicItem } from '@/features/duka/catalogue';
import type { PublicReviews } from '@/features/reviews/public-reviews';
import type { PublicNews } from '@/features/social/public-news';
import { DukaView } from '@/features/duka/duka-view';
import { buildJsonLd, buildMetadata, headTags, jsonLdString, type PublicBusiness } from '@/features/duka/meta';
import { apiBaseUrl, publicApiUrl, siteUrl } from '@/lib/env';
import { serverFetch } from '@/lib/server-fetch';
import type { PublicStories } from '@/features/community/public-stories';

/**
 * The public shop page ("Duka"). It is the only Pages Router route and ships NO JavaScript at all
 * (`unstable_runtimeJS: false`): the PRD budget is ≤100 KB gzipped JS, and the App Router runtime
 * alone is ~170 KB. Everything on it is a plain link or text, so nothing needs hydration — which
 * also means it works with scripts blocked or failing on a bad 2G connection.
 */
// `maxDuration` is ignored when self-hosting; it only lets the generated route types (which
// accept maxDuration/runtime/regions) tolerate the experimental flag.
export const config = { maxDuration: 10, unstable_runtimeJS: false };

interface Props {
  locale: string;
  siteUrl: string;
  nowIso: string;
  biz: PublicBusiness | null;
  items: PublicItem[];
  nextCursor: string | null;
  reviews: PublicReviews | null;
  news: PublicNews | null;
  arrivals: PublicArrivals | null;
  drops: PublicArrivals | null;
  tab?: 'shop' | 'posts';
  stories?: PublicStories | null;
  views?: Record<string, number>;
  pixelBase?: string;
}

export const getServerSideProps: GetServerSideProps<Props> = async ({ params, query, req, res }) => {
  const locale = resolveLocale(req.headers.cookie, req.headers['accept-language']);
  const slug = String(params?.slug ?? '').toLowerCase();
  const client = createApiClient({
    baseUrl: apiBaseUrl(),
    clientId: 'web-ssr/0.1.0',
    fetch: serverFetch,
  });
  const tab = query['tab'] === 'posts' ? 'posts' : 'shop';
  const cursor = typeof query['cursor'] === 'string' ? query['cursor'] : undefined;
  const [result, itemsResult, reviewsResult, newsResult, arrivalsResult, dropsResult] = await Promise.all([
    client.GET('/v1/public/businesses/{slug}', { params: { path: { slug }, query: { lang: locale as 'rw' } } }),
    // The catalogue is an extra: if it fails the shop page still renders without it.
    client.GET('/v1/public/businesses/{slug}/items', { params: { path: { slug }, query: { lang: locale as 'rw', limit: 12, ...(cursor ? { cursor } : {}) } } }).catch(() => null),
    client.GET('/v1/public/businesses/{slug}/reviews', { params: { path: { slug }, query: { limit: 5 } } }).catch(() => null),
    // 404 while the feature is off: the page then has no news section and no follow link.
    client.GET('/v1/public/businesses/{slug}/posts', { params: { path: { slug }, query: { lang: locale as 'rw', limit: tab === 'posts' ? 12 : 3 } } }).catch(() => null),
    client.GET('/v1/public/businesses/{slug}/arrivals', { params: { path: { slug }, query: { lang: locale as 'rw', limit: 4 } } }).catch(() => null),
    client.GET('/v1/public/businesses/{slug}/arrivals', { params: { path: { slug }, query: { lang: locale as 'rw', limit: 3, upcoming: true } } }).catch(() => null),
  ]);
  const [storiesResult, viewsResult] = tab === 'posts'
    ? await Promise.all([
        client.GET('/v1/public/businesses/{slug}/stories', { params: { path: { slug }, query: { lang: locale as 'rw' } } }).catch(() => null),
        client.GET('/v1/public/businesses/{slug}/post-views', { params: { path: { slug } } }).catch(() => null),
      ])
    : [null, null];
  const items = itemsResult?.data?.items ?? [];
  const nextCursor = itemsResult?.data?.next_cursor ?? null;
  const reviews = reviewsResult?.data ?? null;
  const news = newsResult?.data ?? null;
  const arrivals = arrivalsResult?.data ?? null;
  const drops = dropsResult?.data ?? null;

  // Language is chosen by cookie/Accept-Language, never by URL, so the cache must vary on both.
  res.setHeader('Vary', 'Cookie, Accept-Language');
  if (result.response.status === 404) {
    res.statusCode = 404;
    res.setHeader('Cache-Control', 'public, max-age=0, s-maxage=30');
    res.setHeader('X-Robots-Tag', 'noindex');
    return { props: { locale, siteUrl: siteUrl(), nowIso: new Date().toISOString(), biz: null, items: [], nextCursor: null, reviews: null, news: null, arrivals: null, drops: null } };
  }
  if (!result.data) throw new Error(`public business fetch failed: ${result.response.status}`);
  // A retired address (the owner used their one free change): send visitors, QR scans and search
  // engines to the canonical one permanently — old links and printed kits never break.
  if (result.data.slug !== slug) {
    return { redirect: { destination: `/${result.data.slug}`, permanent: true } };
  }
  // A shop address as a subdomain is a paid feature; without it, send the visitor to the path form.
  const root = process.env['REKEBO_ROOT_DOMAIN'];
  const host = (req.headers.host ?? '').split(':')[0]!.toLowerCase();
  if (root && host === `${slug}.${root}` && !result.data.premium_subdomain) {
    return { redirect: { destination: `https://${root}/${slug}`, permanent: false } };
  }
  res.setHeader('Vary', 'Host, Cookie, Accept-Language');
  res.setHeader('Cache-Control', 'public, max-age=0, s-maxage=60, stale-while-revalidate=300');
  return { props: { locale, siteUrl: siteUrl(), nowIso: new Date().toISOString(), biz: result.data, items, nextCursor, reviews, news, arrivals, drops, tab, stories: storiesResult?.data ?? null, views: viewsResult?.data?.counts ?? {}, pixelBase: publicApiUrl() } };
};

export default function DukaPage({ locale, siteUrl: origin, nowIso, biz, items, nextCursor, reviews, news, arrivals, drops, tab = 'shop', stories = null, views = {}, pixelBase }: Props) {
  const m = messages[locale as keyof typeof messages] ?? messages.rw;
  const t = (key: string, values?: Record<string, string | number>) => translate(m, key, values);

  if (!biz) {
    return (
      <>
        <Head>
          <title>{t('duka.notFoundTitle')}</title>
          <meta name="robots" content="noindex" />
        </Head>
        <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 p-6">
          <h1 className="text-2xl font-bold">{t('duka.notFoundTitle')}</h1>
          <p className="text-gray-700">{t('duka.notFoundBody')}</p>
          <Link href="/" className="inline-flex min-h-12 items-center justify-center rounded-lg bg-teal-600 px-4 font-semibold text-white">
            {t('duka.backHome')}
          </Link>
        </main>
      </>
    );
  }

  const meta = buildMetadata(biz, origin);
  const thin = !biz.indexable;
  return (
    <>
      <Head>
        <title>{meta.title}</title>
        {thin ? <meta name="robots" content="noindex, follow" /> : null}
        <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
        <meta name="theme-color" content="#17130F" />
        {headTags(meta).map(({ tag, attrs }) => {
          const key = `${tag}:${attrs['name'] ?? attrs['property'] ?? attrs['rel']}`;
          return tag === 'meta' ? <meta key={key} {...attrs} /> : <link key={key} {...(attrs as { rel: string; href: string })} />;
        })}
      </Head>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(buildJsonLd(biz, origin)) }} />
      <DukaView biz={biz} t={t} locale={locale} now={new Date(nowIso)} items={items} nextCursor={nextCursor} reviews={reviews} news={news} arrivals={arrivals} drops={drops} tab={tab} stories={stories} views={views} pixelBase={pixelBase} />
    </>
  );
}
