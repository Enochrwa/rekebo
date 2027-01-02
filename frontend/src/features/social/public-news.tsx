import type { components } from '@rekebo/api-client';

type T = (key: string, values?: Record<string, string | number>) => string;
export type PublicNews = components['schemas']['PublicPosts'];

/** Server-rendered on the shop page, which ships no JavaScript: following is a plain link, and a
 *  view is counted by a 1x1 image that only loads when the post scrolls near. */
export function PublicNewsSection({ data, slug, t, views = {}, pixelBase }: { data: PublicNews; slug: string; t: T; views?: Record<string, number>; pixelBase?: string | undefined }) {
  return (
    <section id="news" aria-labelledby="news-h" className="space-y-3 px-4 pt-6">
      <h2 id="news-h" className="rk-section-title">{t('social.news')}</h2>
      <p className="text-sm text-gray-600">{t('social.followers', { count: data.followers })}</p>
      <a href={`/me/following?shop=${encodeURIComponent(slug)}`} rel="nofollow" className="rk-btn rk-btn-secondary w-full">
        {t('social.followShop')}
      </a>
      <ul className="space-y-3">
        {data.items.map((p) => {
          const photo = p.photos[0]?.variants as Record<string, { url: string; width: number; height: number }> | undefined;
          const main = photo?.['w480'];
          return (
            <li key={p.id} id={`post-${p.id}`} className="rk-card space-y-2">
              <p className="text-xs text-gray-600">{t(`social.${p.kind}`)} · {p.published_at.slice(0, 10)}</p>
              <p className="whitespace-pre-wrap text-sm" lang={p.lang}>{p.body}</p>
              {main ? <img src={main.url} width={main.width} height={main.height} loading="lazy" alt="" className="h-auto w-full rounded-2xl bg-gray-100" /> : null}
              {views[p.id] ? <p className="text-xs text-gray-600">{t('community.views', { count: views[p.id]! })}</p> : null}
              {pixelBase ? <img src={`${pixelBase}/v1/public/views/post/${p.id}`} width={1} height={1} alt="" loading="lazy" /> : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
