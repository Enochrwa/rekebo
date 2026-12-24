import type { components } from '@rekebo/api-client';
import type { PartGradeCode } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Linking, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, Chip, ErrorBanner, Muted, TextField, useTheme } from '@/ui';
import { GradeChips } from './common';
import { StateChips, when } from './Orders';
import { whole } from './orders-model';

type Ask = components['schemas']['PartAskOut'];
const HOURS = [2, 6, 24, 48, 72] as const;
const REASONS = ['out_of_stock', 'wrong_model', 'cannot_supply', 'other'] as const;

/** The supplier: answer each request by setting the part aside or saying no. */
export function PartAsksScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const [state, setState] = useState<'active' | 'closed'>('active');
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'part-asks', state, locale],
    refetchInterval: 30_000,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/part-asks', { params: { path: { business_id: businessId }, query: { state, lang: locale, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Muted>{t('partOrders.asksIntro')}</Muted>
      <StateChips value={state} onChange={setState} />
      {list.error ? <ErrorBanner error={list.error} /> : null}
      {list.isSuccess && items.length === 0 ? <Banner>{t('partOrders.empty')}</Banner> : null}
      {items.map((a) => <AskCard key={a.id} ask={a} businessId={businessId} />)}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

function AskCard({ ask, businessId }: { ask: Ask; businessId: string }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [price, setPrice] = useState(ask.listing_price ? String(ask.listing_price) : '');
  const [grade, setGrade] = useState<PartGradeCode | ''>(ask.listing_grade ?? 'oem');
  const [warranty, setWarranty] = useState(String(ask.listing_warranty_days ?? 0));
  const [hours, setHours] = useState<number>(24);
  const [note, setNote] = useState('');
  const [declining, setDeclining] = useState(false);
  const act = useMutation({
    mutationFn: (a: { verb: 'hold' | 'collected' } | { verb: 'decline'; reason: (typeof REASONS)[number] }) => {
      const params = { path: { business_id: businessId, line_id: ask.id } };
      if (a.verb === 'hold') return call(auth.client.POST('/v1/businesses/{business_id}/part-asks/{line_id}/hold', { params, body: { price: whole(price), part_grade: grade as PartGradeCode, warranty_days: whole(warranty), hold_hours: hours, note: note.trim() } }));
      if (a.verb === 'decline') return call(auth.client.POST('/v1/businesses/{business_id}/part-asks/{line_id}/decline', { params, body: { reason: a.reason } }));
      return call(auth.client.POST('/v1/businesses/{business_id}/part-asks/{line_id}/collected', { params }));
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['biz', businessId, 'part-asks'] }),
  });
  const s = ask.shop;
  return (
    <Card testID={`ask-${ask.id}`}>
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{ask.title}</Text>
        <Muted>{[tt('partOrders.summary', { quantity: ask.quantity, category: ask.category_name }), ask.model_name, ask.max_price ? tt('partOrders.budget', { price: money(ask.max_price) }) : null].filter(Boolean).join(' · ')}</Muted>
        <Text style={{ color: th.text, fontWeight: '600' }}>{tt(`partOrders.askStatus.${ask.status}`)}</Text>
        {ask.note ? <Text style={{ color: th.text }}>{`“${ask.note}”`}</Text> : null}
        {ask.listing_title ? <Muted>{tt('partOrders.yourListing', { title: ask.listing_title, stock: ask.listing_stock ?? 0 })}</Muted> : null}
        {s ? <Muted>{[s.name, s.area_name, s.distance_m != null ? tt('parts.away', { km: (s.distance_m / 1000).toFixed(1) }) : null].filter(Boolean).join(' · ')}</Muted> : null}
        {s?.contact_phone ? <Button title={t('parts.call')} variant="ghost" onPress={() => void Linking.openURL(`tel:${s.contact_phone}`)} /> : null}
        {ask.hold_until && (ask.status === 'held' || ask.status === 'chosen') ? <Muted>{tt('partOrders.heldUntil', { date: when(ask.hold_until) })}</Muted> : null}
        {ask.status === 'asked' && ask.order_status === 'open' ? (
          <View style={{ gap: 8 }}>
            <TextField label={t('partOrders.price')} value={price} onChangeText={setPrice} keyboardType="number-pad" maxLength={11} testID={`price-${ask.id}`} />
            <GradeChips value={grade} onChange={setGrade} />
            <TextField label={t('partOrders.warranty')} value={warranty} onChangeText={setWarranty} keyboardType="number-pad" maxLength={3} testID={`warranty-${ask.id}`} />
            <Muted>{t('partOrders.holdFor')}</Muted>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {HOURS.map((h) => <Chip key={h} label={tt('partOrders.hours', { count: h })} selected={hours === h} onPress={() => setHours(h)} testID={`hours-${h}`} />)}
            </View>
            <TextField label={t('partOrders.message')} value={note} onChangeText={setNote} maxLength={160} testID={`message-${ask.id}`} />
            <Button title={t('partOrders.hold')} disabled={!(whole(price) > 0 && grade)} loading={act.isPending} onPress={() => act.mutate({ verb: 'hold' })} testID={`hold-${ask.id}`} />
          </View>
        ) : null}
        {ask.status === 'chosen' ? <Button title={t('partOrders.markCollected')} disabled={act.isPending} onPress={() => act.mutate({ verb: 'collected' })} testID={`done-${ask.id}`} /> : null}
        {['asked', 'held', 'chosen'].includes(ask.status) && !declining ? <Button title={t('partOrders.decline')} variant="ghost" onPress={() => setDeclining(true)} testID={`decline-${ask.id}`} /> : null}
        {['asked', 'held', 'chosen'].includes(ask.status) && declining ? REASONS.map((r) => <Button key={r} variant="ghost" title={tt(`partOrders.reason.${r}`)} disabled={act.isPending} onPress={() => act.mutate({ verb: 'decline', reason: r })} testID={`why-${r}`} />) : null}
        {act.error ? <ErrorBanner error={act.error} /> : null}
      </View>
    </Card>
  );
}
