import type { components } from '@rekebo/api-client';
import Link from 'next/link';
import { TierBadge } from '@/components/ui/badge';
import { buttonClass } from '@/components/ui/button';
import { Card, isVerifiedTier } from '@/components/ui/card';
import { ShopAvatar } from '@/components/ui/shop-avatar';
import { directionsUrl, telHref, whatsappChat } from '../shop/share';
import { distanceLabel, pickVariant, priceRange } from '@/lib/format';
import { freshnessClass, freshnessInfo } from '@/lib/freshness';

export type SearchShop = components['schemas']['SearchShopOut'];
type T = (key: string, values?: Record<string, string | number>) => string;

export { TierBadge };

export function ResultCard({ shop, t, locale, now }: { shop: SearchShop; t: T; locale: string; now: Date }) {
  const logo = pickVariant(shop.logo?.variants, ['sq128', 'sq256']);
  const wa = shop.whatsapp_phone ?? shop.contact_phone;
  const dist = shop.distance_m != null ? distanceLabel(shop.distance_m) : null;
  return (
    <Card as="li" link verified={isVerifiedTier(shop.verification_tier)} className="space-y-3">
      <div className="flex items-start gap-3">
        <ShopAvatar slug={shop.slug} src={logo?.url} size={56} />
        <div className="min-w-0 flex-1 space-y-1">
          <h3 className="rk-section-title">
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
          {shop.categories.length ? <p className="text-sm text-gray-600">{shop.categories.join(', ')}</p> : null}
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

      <div className="flex flex-wrap gap-2">
        {shop.contact_phone ? <a href={telHref(shop.contact_phone)} className={buttonClass('primary', 'flex-1')}>{t('duka.call')}</a> : null}
        {wa ? <a href={whatsappChat(wa, t('duka.greeting', { name: shop.name }))} rel="noopener" className={buttonClass('whatsapp', 'flex-1')}>{t('duka.whatsapp')}</a> : null}
        {shop.location ? <a href={directionsUrl(shop.location.lat, shop.location.lng)} rel="noopener" className={buttonClass('secondary', 'flex-1')}>{t('duka.directions')}</a> : null}
      </div>
    </Card>
  );
}
