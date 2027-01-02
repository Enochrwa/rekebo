import { Text, View } from 'react-native';
import type { components } from '@rekebo/api-client';
import { callShop, whatsappShop } from '@/lib/contact';
import { useI18n } from '@/lib/i18n';
import { formatDistance, formatPrice, freshnessInfo, telUrl, whatsappUrl, type Freshness } from '@/lib/search';
import { Button, Card, FreshnessChip, Pattern, TierBadge, useTheme } from '@/ui';

export type SearchShop = components['schemas']['SearchShopOut'];

export function ShopCard({ shop, onOpen, now = new Date() }: { shop: SearchShop; onOpen: () => void; now?: Date }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const distance = formatDistance(shop.distance_m, locale);
  const hasCall = !!telUrl(shop.contact_phone);
  const hasWa = !!whatsappUrl(shop.whatsapp_phone ?? shop.contact_phone);
  return (
    <Card onPress={onOpen} label={shop.name} testID={`shop-${shop.slug}`} verified={shop.verification_tier === 'verified' || shop.verification_tier === 'trusted'}>
      <Pattern seed={shop.slug} height={88} />
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
        <Text style={{ flex: 1, color: th.text, fontSize: 17, fontWeight: '700' }}>{shop.name}</Text>
        <TierBadge tier={shop.verification_tier} />
      </View>
      <Text style={{ color: th.textMuted }}>
        {[shop.area_name, shop.address_hint].filter(Boolean).join(' · ')}
      </Text>
      {distance ? (
        <Text style={{ color: th.text }} accessibilityLabel={shop.distance_is_approximate ? `${distance} ${t('mobile.find.approx')}` : distance}>
          {distance}
          {shop.distance_is_approximate ? ` (${t('mobile.find.approx')})` : ''}
        </Text>
      ) : null}
      {shop.matched_items.slice(0, 3).map((it) => {
        const price = formatPrice(it.price_min, it.price_max, 'RWF', locale);
        const fresh = freshnessInfo(it.freshness as Freshness, null, now, locale);
        return (
          <View key={it.id} style={{ gap: 4 }}>
            <Text style={{ color: th.text }}>
              {it.title} · {price ?? t('mobile.common.askPrice')}
            </Text>
            <FreshnessChip level={fresh.level} />
          </View>
        );
      })}
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <View style={{ flex: 1 }}>
          <Button title={t('mobile.contact.call')} variant="secondary" disabled={!hasCall} onPress={() => void callShop(shop.contact_phone)} testID={`call-${shop.slug}`} />
        </View>
        <View style={{ flex: 1 }}>
          <Button title={t('mobile.contact.whatsapp')} variant="secondary" disabled={!hasWa} onPress={() => void whatsappShop(shop.whatsapp_phone ?? shop.contact_phone)} testID={`wa-${shop.slug}`} />
        </View>
      </View>
    </Card>
  );
}
