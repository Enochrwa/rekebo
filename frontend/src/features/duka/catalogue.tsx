import type { components } from '@rekebo/api-client';
import { freshnessClass, freshnessInfo } from '@/lib/freshness';
import { pickVariant, priceRange } from '@/lib/format';

export type PublicItem = components['schemas']['PublicItemOut'];
type T = (key: string, values?: Record<string, string | number>) => string;

/** Server-rendered catalogue: plain HTML, no scripts. "More" is an ordinary link (?cursor=…). */
export function Catalogue({ items, nextCursor, slug, t, locale, now }: {
  items: PublicItem[]; nextCursor: string | null; slug: string; t: T; locale: string; now: Date;
}) {
  if (items.length === 0) return null;
  return (
    <section id="catalogue" aria-labelledby="duka-catalogue" className="px-4 pt-6">
      <h2 id="duka-catalogue" className="mb-2 text-lg font-semibold">{t('duka.catalogue.title')}</h2>
      <ul className="space-y-3">
        {items.map((it) => {
          const img = pickVariant(it.photos[0]?.variants, ['w480', 'w960']);
          const price = priceRange(it.price_min, it.price_max, locale);
          const f = freshnessInfo(it.freshness, it.last_confirmed_at, now, locale);
          return (
            <li key={it.id} className="flex gap-3 rounded-lg border border-gray-200 p-3">
              {img ? <img src={img.url} width={96} height={72} loading="lazy" alt="" className="h-[72px] w-24 shrink-0 rounded-lg bg-gray-100 object-cover" /> : null}
              <div className="min-w-0 space-y-1">
                <h3 className="font-semibold leading-tight">{it.title}</h3>
                <p className="text-sm text-gray-600">{it.category.name}{it.grade ? ` · ${t(`duka.catalogue.grade.${it.grade}`)}` : ''}</p>
                <p className="font-medium">{price ?? t('duka.catalogue.askPrice')}</p>
                <p className="flex flex-wrap gap-2 text-xs">
                  <span className={`rounded-full px-2 py-0.5 ${freshnessClass[f.tone]}`}>{t(f.key, f.values)}</span>
                  {it.in_stock === true ? <span className="rounded-full bg-leaf-50 px-2 py-0.5 text-leaf-900">{t('duka.catalogue.inStock')}</span> : null}
                  {it.in_stock === false ? <span className="rounded-full bg-gray-100 px-2 py-0.5 text-gray-700">{t('duka.catalogue.outOfStock')}</span> : null}
                </p>
              </div>
            </li>
          );
        })}
      </ul>
      {nextCursor ? <p className="pt-3"><a href={`/${slug}?cursor=${encodeURIComponent(nextCursor)}#catalogue`} className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('duka.catalogue.more')}</a></p> : null}
    </section>
  );
}
