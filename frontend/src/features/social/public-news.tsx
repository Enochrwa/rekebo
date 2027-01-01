import type { components } from '@rekebo/api-client';

type T = (key: string, values?: Record<string, string | number>) => string;
export type PublicNews = components['schemas']['PublicPosts'];

/** Server-rendered on the shop page, which ships no JavaScript: following is a plain link. */
export function PublicNewsSection({ data, slug, t }: { data: PublicNews; slug: string; t: T }) {
  return (
    <section id="news" aria-labelledby="news-h" className="space-y-3 px-4 pt-6">
      <h2 id="news-h" className="text-lg font-semibold">{t('social.news')}</h2>
      <p className="text-sm text-gray-600">{t('social.followers', { count: data.followers })}</p>
      <a href={`/me/following?shop=${encodeURIComponent(slug)}`} rel="nofollow" className="flex min-h-12 items-center justify-center rounded-lg border border-teal-600 font-semibold text-teal-700">
        {t('social.followShop')}
      </a>
      <ul className="space-y-3">
        {data.items.map((p) => {
          const photo = p.photos[0]?.variants as Record<string, { url: string; width: number; height: number }> | undefined;
          const main = photo?.['w480'];
          return (
            <li key={p.id} className="space-y-1 rounded-lg border border-gray-200 p-3">
              <p className="text-xs text-gray-600">{t(`social.${p.kind}`)} · {p.published_at.slice(0, 10)}</p>
              <p className="whitespace-pre-wrap text-sm" lang={p.lang}>{p.body}</p>
              {main ? <img src={main.url} width={main.width} height={main.height} loading="lazy" alt="" className="h-auto w-full rounded-lg bg-gray-100" /> : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
