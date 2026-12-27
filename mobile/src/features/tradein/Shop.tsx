import type { components } from '@rekebo/api-client';
import type { DeviceChecks } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { CHECK_NAMES } from '@/features/market/common';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, Chip, EmptyState, ErrorBanner, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';
import { ValueSummary, type DeviceValue } from './Value';

export type ShopTradeIn = components['schemas']['ShopTradeInOut'];
const digits = (v: string) => v.replace(/\D/g, '');

export function ShopTradeInsScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const shop = useQuery({ queryKey: ['biz', businessId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}', { params: { path: { business_id: businessId } } })) });
  const role = shop.data?.my_role;
  const [view, setView] = useState<'open' | 'answered'>('open');
  const key = ['biz', businessId, 'trade-ins'];
  const list = useInfiniteQuery({
    queryKey: [...key, view, locale],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/trade-ins', { params: { path: { business_id: businessId }, query: { view, lang: locale as 'en', ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <View style={{ flexDirection: 'row', gap: 8 }} accessibilityRole="radiogroup">
        <Chip label={tt('tradeIn.shop.toAnswer')} selected={view === 'open'} onPress={() => setView('open')} />
        <Chip label={tt('tradeIn.shop.answered')} selected={view === 'answered'} testID="view-answered" onPress={() => setView('answered')} />
      </View>
      {list.data?.pages[0]?.can_offer === false ? <Banner kind="info">{tt('tradeIn.shop.verify')}</Banner> : null}
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={tt('tradeIn.shop.empty')} /> : null}
      {items.map((x) => <ShopCard key={x.id} businessId={businessId} trade={x} manage={role === 'owner' || role === 'manager'} onChanged={() => void qc.invalidateQueries({ queryKey: key })} />)}
      {list.hasNextPage ? <Button title={tt('tradeIn.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

export function ShopCard({ businessId, trade: x, manage, onChanged }: { businessId: string; trade: ShopTradeIn; manage: boolean; onChanged: () => void }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const [amount, setAmount] = useState(x.my_offer ? String(x.my_offer.amount) : '');
  const [note, setNote] = useState(x.my_offer?.note ?? '');
  const [code, setCode] = useState('');
  const [open, setOpen] = useState(false);
  const [revising, setRevising] = useState(false);
  const [guide, setGuide] = useState<DeviceValue | null>(null);
  const path = { business_id: businessId, trade_in_id: x.id };
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: onChanged });
  const mine = x.my_offer;
  const won = x.status === 'accepted' && mine?.status === 'accepted';
  const offering = manage && x.status === 'open';
  const body = { amount: Number(amount), note };
  const checks = x.device.checks as DeviceChecks;
  const amountFields = (
    <>
      <TextField label={tt('tradeIn.shop.amount')} value={amount} onChangeText={(v) => setAmount(digits(v))} keyboardType="number-pad" testID={`amount-${x.id}`} />
      <TextField label={tt('tradeIn.shop.note')} value={note} onChangeText={setNote} maxLength={300} />
    </>
  );
  return (
    <Card testID={`shop-trade-${x.id}`}>
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{x.device.model_name ?? x.device.category_name}</Text>
        <Muted>{[tt('market.gradeN', { grade: x.device.grade.toUpperCase() }), x.district_name, tt(`tradeIn.status.${x.status}`)].filter(Boolean).join(', ')}</Muted>
        <Button title={tt('tradeIn.shop.sellerSays')} variant="ghost" onPress={() => setOpen((v) => !v)} />
        {open ? (['powers_on', ...CHECK_NAMES] as const).map((name) => (
          <Muted key={name}>{`${tt(`market.checks.${name}`)}: ${tt(`market.value.${name === 'powers_on' ? (checks.powers_on ? 'yes' : 'no') : checks[name]}`)}`}</Muted>
        )) : null}
        {x.note ? <Text style={{ color: th.text }}>{x.note}</Text> : null}
        {x.target ? <Banner kind="info">{`${tt('tradeIn.upgradeFor', { title: x.target.title })} (${money(x.target.price, x.target.currency)})`}</Banner> : null}
        {mine ? <Text style={{ color: th.text, fontWeight: '600' }}>{`${tt('tradeIn.shop.yours', { amount: money(mine.amount, mine.currency) })}${mine.status === 'offered' ? '' : ` (${tt(`tradeIn.${mine.status}`)})`}`}</Text> : null}
        {mine?.revised_amount ? <Banner kind="info">{tt('tradeIn.shop.waiting', { amount: money(mine.revised_amount, mine.currency) })}</Banner> : null}
        {x.device.device_model_id && (offering || won) ? <Button title={tt('tradeIn.shop.guide')} variant="ghost" onPress={() => act.mutate(async () => { setGuide(await call(auth.client.GET('/v1/businesses/{business_id}/price-guide', { params: { path: { business_id: businessId }, query: { device_model_id: x.device.device_model_id!, grade: x.device.grade } } }))); })} /> : null}
        {guide ? <ValueSummary value={guide} /> : null}
        {act.error ? <ErrorBanner error={act.error} /> : null}
        {offering ? (
          <>
            {amountFields}
            <Button title={tt(mine ? 'tradeIn.shop.change' : 'tradeIn.shop.send')} testID={`offer-send-${x.id}`} loading={act.isPending} disabled={!Number(amount)} onPress={() => act.mutate(() => call(auth.client.PUT('/v1/businesses/{business_id}/trade-ins/{trade_in_id}/offer', { params: { path }, body })))} />
            {mine ? <Button title={tt('tradeIn.shop.withdraw')} variant="ghost" onPress={() => act.mutate(() => call(auth.client.DELETE('/v1/businesses/{business_id}/trade-ins/{trade_in_id}/offer', { params: { path } })))} /> : null}
          </>
        ) : null}
        {manage && won && !mine.revised_amount ? (
          <>
            <TextField label={tt('tradeIn.shop.enterCode')} value={code} onChangeText={setCode} autoCapitalize="characters" autoCorrect={false} testID={`code-${x.id}`} />
            <Button title={tt('tradeIn.shop.complete')} testID={`complete-${x.id}`} loading={act.isPending} disabled={code.trim().length < 6} onPress={() => act.mutate(() => call(auth.client.POST('/v1/businesses/{business_id}/trade-ins/{trade_in_id}/complete', { params: { path }, body: { code: code.trim() } })))} />
            <Button title={tt('tradeIn.shop.revise')} variant="ghost" onPress={() => setRevising((v) => !v)} />
            {revising ? (
              <>
                {amountFields}
                <Button title={tt('tradeIn.shop.revise')} variant="secondary" disabled={!Number(amount) || Number(amount) === mine.amount} onPress={() => act.mutate(() => call(auth.client.POST('/v1/businesses/{business_id}/trade-ins/{trade_in_id}/revise', { params: { path }, body })))} />
              </>
            ) : null}
          </>
        ) : null}
        {x.received_device_id ? (
          <>
            <Banner kind="success">{tt('tradeIn.shop.received')}</Banner>
            <Button title={tt('tradeIn.shop.resell')} testID="resell" onPress={() => push(router, `/biz/${businessId}/sell?device=${x.received_device_id}`)} />
          </>
        ) : null}
      </View>
    </Card>
  );
}
