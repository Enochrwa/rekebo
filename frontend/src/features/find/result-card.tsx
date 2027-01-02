import type { components } from '@rekebo/api-client';
import Link from 'next/link';
import { Pattern } from '@/components/ui/pattern';
import { directionsUrl, telHref, whatsappChat } from '../shop/share';
import { distanceLabel, pickVariant, priceRange } from '@/lib/format';
import { freshnessClass, freshnessInfo } from '@/lib/freshness';

export type SearchShop = components['schemas']['SearchShopOut'];
type T = (key: string, values?: Record<string, string | number>) => string;

const tierClass: Record<string, string> = {
  none: 'border border-gray-300 text-gray-700',
  basic: 'bg-teal-50 text-teal-900',
  verified: 'bg-leaf-50 text-leaf-900',
  trusted: 'bg-gold-50 text-gray-900 border border-gold-500',
};

export function TierBadge({ tier, t }: { tier: string; t: T }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${tierClass[tier] ?? tierClass['none']}`}>{t(`duka.tier.${tier}`)}</span>;
}

export function ResultCard({ shop, t, locale, now }: { shop: SearchShop; t: T; locale: string; now: Date }) {
  const logo = pickVariant(shop.logo?.variants, ['sq128', 'sq256']);
  const wa = shop.whatsapp_phone ?? shop.contact_phone;
  const dist = shop.distance_m != null ? distanceLabel(shop.distance_m) : null;
  return (
    <li className={`rk-card space-y-3 ${shop.verification_tier === 'verified' || shop.verification_tier === 'trusted' ? 'rk-verified' : ''}`}>
      <div className="flex items-start gap-3">
        {logo ? <img src={logo.url} width={48} height={48} alt="" loading="lazy" className="size-12 shrink-0 rounded-lg border border-gray-200 object-cover" /> : <Pattern seed={shop.slug} className="size-12 shrink-0 rounded-lg" />}
        <div className="min-w-0 flex-1 space-y-1">
          <h3 className="text-lg font-semibold leading-tight">
            <Link href={`/${shop.slug}`} className="hover:underline">{shop.name}</Link>
          </h3>
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-gray-600">
            <TierBadge tier={shop.verification_tier} t={t} />
            {shop.area_name ? <span>{shop.area_name}</span> : null}
            {dist ? (
              <span>
                {shop.distance_is_approximate ? `${t('find.card.approx')} ` : ''}
                {t(`find.card.distance.${dist.unit}`, { value: dist.value })}
              </span>
            ) : null}
          </p>
          {shop.categories.length ? <p className="text-sm text-gray-700">{shop.categories.join(' · ')}</p> : null}
        </div>
      </div>

      {shop.matched_items.length ? (
        <ul aria-label={t('find.card.matched')} className="space-y-1 border-t border-gray-100 pt-2">
          {shop.matched_items.map((it) => {
            const f = freshnessInfo(it.freshness, null, now, locale);
            const price = priceRange(it.price_min, it.price_max, locale);
            return (
              <li key={it.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-sm">
                <span className="font-medium">{it.title}</span>
                <span className="flex items-center gap-2">
                  <span>{price ?? t('find.card.askPrice')}</span>
                  <span className={`rounded-full px-2 py-0.5 text-xs ${freshnessClass[f.tone]}`}>{t(`freshness.short.${it.freshness}`)}</span>
                </span>
              </li>
            );
          })}
        </ul>
      ) : null}

      <div className="flex gap-2">
        {shop.contact_phone ? <a href={telHref(shop.contact_phone)} className="flex min-h-12 flex-1 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">{t('duka.call')}</a> : null}
        {wa ? <a href={whatsappChat(wa, t('duka.greeting', { name: shop.name }))} rel="noopener" className="flex min-h-12 flex-1 items-center justify-center rounded-lg bg-leaf-700 font-semibold text-white">{t('duka.whatsapp')}</a> : null}
        {shop.location ? <a href={directionsUrl(shop.location.lat, shop.location.lng)} rel="noopener" className="flex min-h-12 flex-1 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('duka.directions')}</a> : null}
      </div>
    </li>
  );
}
