import type { components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Linking, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, Chip, ErrorBanner, Muted, useTheme } from '@/ui';

type Order = components['schemas']['PartOrderOut'];
type Line = Order['lines'][number];
export const when = (iso: string) => new Date(iso).toLocaleString();

export function StateChips({ value, onChange }: { value: 'active' | 'closed'; onChange: (v: 'active' | 'closed') => void }) {
  const { t } = useI18n();
  return (
    <View style={{ flexDirection: 'row', gap: 8 }}>
      {(['active', 'closed'] as const).map((s) => <Chip key={s} label={t(`partOrders.${s}`)} selected={value === s} onPress={() => onChange(s)} testID={`state-${s}`} />)}
    </View>
  );
}

/** The asking shop: offers side by side, pick one, mark it collected. */
export function PartOrdersScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const [state, setState] = useState<'active' | 'closed'>('active');
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'part-orders', state, locale],
    refetchInterval: 30_000,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/part-orders', { params: { path: { business_id: businessId }, query: { state, lang: locale, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Muted>{t('partOrders.intro')}</Muted>
      <Button title={t('partOrders.new')} onPress={() => push(router, `/biz/${businessId}/parts`)} testID="new-order" />
      <StateChips value={state} onChange={setState} />
      {list.error ? <ErrorBanner error={list.error} /> : null}
      {list.isSuccess && items.length === 0 ? <Banner>{t('partOrders.empty')}</Banner> : null}
      {items.map((o) => <OrderCard key={o.id} order={o} businessId={businessId} />)}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

function OrderCard({ order, businessId }: { order: Order; businessId: string }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const act = useMutation({
    mutationFn: (a: { verb: 'accept'; line: string } | { verb: 'cancel' | 'collected' }) => {
      const params = { path: { business_id: businessId, order_id: order.id }, query: { lang: locale } };
      if (a.verb === 'accept') return call(auth.client.POST('/v1/businesses/{business_id}/part-orders/{order_id}/accept', { params, body: { line_id: a.line } }));
      if (a.verb === 'cancel') return call(auth.client.POST('/v1/businesses/{business_id}/part-orders/{order_id}/cancel', { params }));
      return call(auth.client.POST('/v1/businesses/{business_id}/part-orders/{order_id}/collected', { params }));
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['biz', businessId, 'part-orders'] }),
  });
  const live = order.status === 'open' || order.status === 'reserved';
  return (
    <Card testID={`order-${order.id}`}>
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{order.title}</Text>
        <Muted>{[tt('partOrders.summary', { quantity: order.quantity, category: order.category_name }), order.model_name, order.max_price ? tt('partOrders.budget', { price: money(order.max_price) }) : null].filter(Boolean).join(' · ')}</Muted>
        <Text style={{ color: th.text, fontWeight: '600' }}>{tt(`partOrders.status.${order.status}`)}</Text>
        {order.status === 'open' ? <Muted>{tt('partOrders.closesAt', { date: when(order.expires_at) })}</Muted> : null}
        {order.lines.map((l) => <Offer key={l.id} line={l} maxPrice={order.max_price ?? null} canAccept={order.status === 'open' && l.status === 'held'} busy={act.isPending} onAccept={() => act.mutate({ verb: 'accept', line: l.id })} />)}
        {act.error ? <ErrorBanner error={act.error} /> : null}
        {order.status === 'reserved' ? <Button title={t('partOrders.collected')} disabled={act.isPending} onPress={() => act.mutate({ verb: 'collected' })} testID={`collected-${order.id}`} /> : null}
        {live ? <Button title={t('partOrders.cancel')} variant="ghost" disabled={act.isPending} onPress={() => act.mutate({ verb: 'cancel' })} testID={`cancel-${order.id}`} /> : null}
      </View>
    </Card>
  );
}

function Offer({ line, maxPrice, canAccept, busy, onAccept }: { line: Line; maxPrice: number | null; canAccept: boolean; busy: boolean; onAccept: () => void }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const s = line.supplier;
  const whatsapp = s?.whatsapp_phone ?? s?.contact_phone;
  const price = line.price ? money(line.price) : line.listing_price ? tt('partOrders.listed', { price: money(line.listing_price) }) : null;
  return (
    <View style={{ gap: 4, borderTopWidth: 1, borderColor: th.border, paddingTop: 8 }}>
      <Text style={{ color: th.text, fontWeight: line.status === 'chosen' ? '800' : '600' }}>{[s?.name ?? line.listing_title, price].filter(Boolean).join(' · ')}</Text>
      <Muted>{[tt(`partOrders.line.${line.status}`), line.decline_reason ? tt(`partOrders.reason.${line.decline_reason}`) : null].filter(Boolean).join(' · ')}</Muted>
      {line.part_grade ? <Muted>{`${tt(`quotes.grades.${line.part_grade}`)} · ${line.warranty_days ? tt('parts.warranty', { days: line.warranty_days }) : t('parts.noWarranty')}`}</Muted> : null}
      {line.price && maxPrice && line.price > maxPrice ? <Text style={{ color: th.danger }}>{t('partOrders.overBudget')}</Text> : null}
      {line.hold_until && (line.status === 'held' || line.status === 'chosen') ? <Muted>{tt('partOrders.heldUntil', { date: when(line.hold_until) })}</Muted> : null}
      {line.note ? <Text style={{ color: th.text }}>{`“${line.note}”`}</Text> : null}
      {line.answer_rate ? <Muted>{tt('partOrders.answers', { ...line.answer_rate })}</Muted> : null}
      {s?.contact_phone && (line.status === 'held' || line.status === 'chosen') ? <Button title={t('parts.call')} variant="secondary" onPress={() => void Linking.openURL(`tel:${s.contact_phone}`)} testID={`call-${line.id}`} /> : null}
      {whatsapp && (line.status === 'held' || line.status === 'chosen') ? <Button title="WhatsApp" variant="ghost" onPress={() => void Linking.openURL(`https://wa.me/${whatsapp.replace(/\D/g, '')}`)} /> : null}
      {canAccept ? <Button title={t('partOrders.accept')} disabled={busy} onPress={onAccept} testID={`accept-${line.id}`} /> : null}
    </View>
  );
}
