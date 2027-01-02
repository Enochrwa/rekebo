import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { callShop, whatsappShop } from '@/lib/contact';
import { useI18n } from '@/lib/i18n';
import { useFlags } from '@/lib/client-config';
import { ShopArrivalsStrip } from '@/features/arrivals/ShopArrivalsStrip';
import { FollowShopButton } from '@/features/social/FollowingScreen';
import { formatPrice, freshnessInfo, type Freshness } from '@/lib/search';
import { Button, Card, Chip, EmptyState, Heading, Loading, Muted, RetryBlock, TierBadge, FreshnessChip, useTheme } from '@/ui';

type Lang = 'rw' | 'en' | 'fr';
const TYPES = ['service', 'product', 'part', 'device'] as const;

export function ShopDetailScreen({ slug }: { slug: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const { feed } = useFlags();
  const lang = locale as Lang;
  const [type, setType] = useState<(typeof TYPES)[number] | null>(null);
  const shop = useQuery({
    queryKey: ['public-shop', slug, lang],
    gcTime: 24 * 3600 * 1000,
    queryFn: () => call(auth.client.GET('/v1/public/businesses/{slug}', { params: { path: { slug }, query: { lang } } })),
  });
  const items = useInfiniteQuery({
    queryKey: ['public-items', slug, lang, type],
    initialPageParam: null as string | null,
    gcTime: 24 * 3600 * 1000,
    queryFn: ({ pageParam }) =>
      call(
        auth.client.GET('/v1/public/businesses/{slug}/items', {
          params: { path: { slug }, query: { lang, ...(type ? { type } : {}), ...(pageParam ? { cursor: pageParam } : {}) } },
        }),
      ),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const list = items.data?.pages.flatMap((p) => p.items) ?? [];
  const now = new Date();

  if (shop.isPending) return <Loading />;
  if (shop.isError && !shop.data) return <RetryBlock error={shop.error} onRetry={() => void shop.refetch()} />;
  const s = shop.data!;
  const wa = s.whatsapp_phone ?? s.contact_phone;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 48 }}>
      <View style={{ gap: 6 }}>
        <Text accessibilityRole="header" style={{ fontSize: 24, fontWeight: '700', color: th.text }}>{s.name}</Text>
        <TierBadge tier={s.verification_tier} />
        <Muted>{[s.area.name, s.address_hint].filter(Boolean).join(' · ')}</Muted>
        {s.description ? <Text style={{ color: th.text }}>{s.description}</Text> : null}
      </View>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <View style={{ flex: 1 }}><Button title={t('mobile.contact.call')} disabled={!s.contact_phone} onPress={() => void callShop(s.contact_phone)} testID="detail-call" /></View>
        <View style={{ flex: 1 }}><Button title={t('mobile.contact.whatsapp')} variant="secondary" disabled={!wa} onPress={() => void whatsappShop(wa)} testID="detail-wa" /></View>
      </View>
      {feed ? <FollowShopButton slug={slug} /> : null}
      {feed ? <ShopArrivalsStrip slug={slug} /> : null}
      <Heading>{t('mobile.detail.catalogue')}</Heading>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <Chip label={t('mobile.find.any')} selected={!type} onPress={() => setType(null)} />
        {TYPES.map((x) => <Chip key={x} label={t(`mobile.itemType.${x}`)} selected={type === x} onPress={() => setType(x)} />)}
      </View>
      {items.isPending ? <Loading /> : null}
      {items.isError ? <RetryBlock error={items.error} hasCache={list.length > 0} onRetry={() => void items.refetch()} /> : null}
      {!items.isPending && !items.isError && list.length === 0 ? <EmptyState title={t('mobile.detail.noItems')} /> : null}
      {list.map((it) => {
        const f = freshnessInfo(it.freshness as Freshness, it.last_confirmed_at, now, locale);
        const price = formatPrice(it.price_min, it.price_max, it.currency, locale);
        return (
          <Card key={it.id} testID={`item-${it.id}`}>
            <Text style={{ color: th.text, fontWeight: '600', fontSize: 16 }}>{it.title}</Text>
            <Text style={{ color: th.text }}>{price ?? t('mobile.common.askPrice')}</Text>
            {it.in_stock === false ? <Muted>{t('mobile.detail.outOfStock')}</Muted> : null}
            <FreshnessChip level={f.level} ago={f.ago} />
          </Card>
        );
      })}
      {items.hasNextPage ? <Button variant="secondary" title={t('mobile.find.loadMore')} loading={items.isFetchingNextPage} onPress={() => void items.fetchNextPage()} /> : null}
    </ScrollView>
  );
}
