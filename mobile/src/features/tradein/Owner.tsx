import type { components } from '@rekebo/api-client';
import { FRESH_CHECKS, ownerStep, type DeviceChecks } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { Linking, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { ChecksFields } from '@/features/market/common';
import { newKey } from '@/features/parts/common';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, Chip, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';

export type TradeIn = components['schemas']['TradeInOut'];
const day = (iso: string) => iso.slice(0, 10);
const chips = { flexDirection: 'row', flexWrap: 'wrap', gap: 8 } as const;

export function StartTradeInScreen({ deviceId, listingId }: { deviceId?: string; listingId?: string }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const [device, setDevice] = useState(deviceId ?? '');
  const [district, setDistrict] = useState('');
  const [note, setNote] = useState('');
  const [checks, setChecks] = useState<DeviceChecks>({ ...FRESH_CHECKS });
  const intent = useRef({ for: '', key: '' });
  const devices = useQuery({ queryKey: ['my-devices-pick'], queryFn: () => call(auth.client.GET('/v1/me/devices', { params: { query: {} } })) });
  const districts = useQuery({ queryKey: ['districts', locale], queryFn: () => call(auth.client.GET('/v1/admin-areas', { params: { query: { level: 'district', lang: locale as 'en' } } })) });
  const target = useQuery({
    queryKey: ['market', 'listing', listingId, locale], enabled: !!listingId, retry: false,
    queryFn: () => call(auth.client.GET('/v1/public/listings/{listing_id}', { params: { path: { listing_id: listingId! }, query: { lang: locale as 'en' } } })),
  });
  const send = useMutation({
    mutationFn: () => {
      const body = { device_id: device, district_id: district, checks, note, target_listing_id: listingId ?? null };
      const what = JSON.stringify(body);
      if (intent.current.for !== what) intent.current = { for: what, key: newKey() };
      return call(auth.client.POST('/v1/me/trade-ins', { params: { header: { 'Idempotency-Key': intent.current.key }, query: { lang: locale as 'en' } }, body }));
    },
    onSuccess: (made) => push(router, `/trade-ins/${made.id}`),
  });
  const active = devices.data?.items.filter((d) => d.status === 'active') ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{tt('tradeIn.send')}</Heading>
      {target.data ? <Banner kind="info">{`${tt('tradeIn.upgradeFor', { title: target.data.title })} (${money(target.data.price, target.data.currency)})`}</Banner> : null}
      {target.error ? <ErrorBanner error={target.error} /> : null}
      {devices.isSuccess && active.length === 0 ? <Muted>{tt('tradeIn.noDevices')}</Muted> : null}
      <Muted>{tt('tradeIn.device')}</Muted>
      <View style={chips} accessibilityRole="radiogroup">
        {active.map((d) => <Chip key={d.id} label={`${[d.brand, d.model_name].filter(Boolean).join(' ') || d.category} (${d.public_code})`} selected={device === d.id} testID={`trade-device-${d.id}`} onPress={() => setDevice(d.id)} />)}
      </View>
      <Muted>{tt('tradeIn.district')}</Muted>
      <View style={chips} accessibilityRole="radiogroup">
        {districts.data?.map((a) => <Chip key={a.id} label={a.name} selected={district === a.id} testID={`district-${a.id}`} onPress={() => setDistrict(a.id)} />)}
      </View>
      <ChecksFields value={checks} onChange={setChecks} />
      <TextField label={tt('tradeIn.note')} value={note} onChangeText={setNote} multiline maxLength={300} />
      <Muted>{tt('tradeIn.privacy')}</Muted>
      {send.error ? <ErrorBanner error={send.error} /> : null}
      <Button title={tt('tradeIn.send')} testID="send-trade-in" loading={send.isPending} disabled={!device || !district} onPress={() => send.mutate()} />
    </ScrollView>
  );
}

export function MyTradeInsScreen() {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const list = useInfiniteQuery({
    queryKey: ['me', 'trade-ins', locale],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/me/trade-ins', { params: { query: { lang: locale as 'en', ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Muted>{tt('tradeIn.intro')}</Muted>
      <Button title={tt('tradeIn.send')} testID="new-trade-in" onPress={() => push(router, '/trade-ins/new')} />
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={tt('tradeIn.none')} /> : null}
      {items.map((x) => (
        <Card key={x.id} label={x.device.model_name ?? x.device.category_name} testID={`trade-${x.id}`} onPress={() => push(router, `/trade-ins/${x.id}`)}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{x.device.model_name ?? x.device.category_name}</Text>
          <Muted>{`${tt(`tradeIn.status.${x.status}`)}, ${tt('tradeIn.offerCount', { count: x.offers.length })}`}</Muted>
          <Muted>{day(x.created_at)}</Muted>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={tt('tradeIn.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

export function TradeInScreen({ id }: { id: string }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [code, setCode] = useState<string | null>(null);
  const key = ['me', 'trade-in', id, locale];
  const q = useQuery({ queryKey: key, refetchInterval: 30_000, queryFn: () => call(auth.client.GET('/v1/me/trade-ins/{trade_in_id}', { params: { path: { trade_in_id: id }, query: { lang: locale as 'en' } } })) });
  const act = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onSettled: () => { void qc.invalidateQueries({ queryKey: key }); void qc.invalidateQueries({ queryKey: ['me', 'trade-ins'] }); },
  });
  if (q.isPending) return <Loading />;
  if (!q.data) return <RetryBlock error={q.error} onRetry={() => void q.refetch()} />;
  const d = q.data;
  const path = { trade_in_id: id };
  const step = ownerStep(d);
  const accepted = d.offers.find((o) => o.status === 'accepted');
  const live = d.status === 'open' || d.status === 'accepted';
  const answer = (agree: boolean) => act.mutate(() => call(auth.client.POST('/v1/me/trade-ins/{trade_in_id}/revision', { params: { path }, body: { agree } })));
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Heading>{d.device.model_name ?? d.device.category_name}</Heading>
      <Muted>{`${tt(`tradeIn.status.${d.status}`)}${live ? `. ${tt('tradeIn.until', { date: day(d.expires_at) })}` : ''}`}</Muted>
      <Muted>{[tt('market.gradeN', { grade: d.device.grade.toUpperCase() }), d.district_name].filter(Boolean).join(', ')}</Muted>
      {d.target ? <Banner kind="info">{`${tt('tradeIn.upgradeFor', { title: d.target.title })}${d.target.available ? '' : `. ${tt('tradeIn.upgradeGone')}`}`}</Banner> : null}
      {step === 'revision' && accepted?.revised_amount ? (
        <Card testID="revision">
          <Text style={{ color: th.text, fontWeight: '700' }}>{tt('tradeIn.revised', { amount: money(accepted.revised_amount, accepted.currency) })}</Text>
          {accepted.revision_note ? <Muted>{accepted.revision_note}</Muted> : null}
          <Button title={tt('tradeIn.agree')} testID="agree" onPress={() => answer(true)} />
          <Button title={tt('tradeIn.refuse')} variant="ghost" onPress={() => answer(false)} />
        </Card>
      ) : null}
      {step === 'handover' ? <Button title={tt('tradeIn.getCode')} testID="get-code" loading={act.isPending} onPress={() => act.mutate(async () => { setCode((await call(auth.client.POST('/v1/me/trade-ins/{trade_in_id}/handover', { params: { path } }))).code); })} /> : null}
      {code && step === 'handover' ? <Banner kind="success">{`${tt('tradeIn.code', { code })}. ${tt('tradeIn.codeHint')}`}</Banner> : null}
      {act.error ? <ErrorBanner error={act.error} /> : null}
      <Heading>{tt('tradeIn.offers')}</Heading>
      <Muted>{d.offers.length === 0 ? tt('tradeIn.status.open') : tt('tradeIn.offerNote')}</Muted>
      {d.offers.map((o) => (
        <Card key={o.id} testID={`offer-${o.id}`}>
          <Text style={{ color: th.text, fontSize: 22, fontWeight: '700' }}>{money(o.amount, o.currency)}</Text>
          {o.shop ? <Muted>{[o.shop.name, tt(`duka.tier.${o.shop.verification_tier}`), o.shop.area_name].filter(Boolean).join(', ')}</Muted> : null}
          {o.you_pay !== null ? <Text style={{ color: th.text }}>{tt('tradeIn.youPay', { amount: money(o.you_pay, o.currency) })}</Text> : null}
          {o.note ? <Muted>{o.note}</Muted> : null}
          {o.status === 'accepted' || o.status === 'declined' ? <Muted>{tt(`tradeIn.${o.status}`)}</Muted> : null}
          {d.status === 'open' && o.status === 'offered' ? <Button title={tt('tradeIn.accept')} testID={`accept-${o.id}`} onPress={() => act.mutate(() => call(auth.client.POST('/v1/me/trade-ins/{trade_in_id}/offers/{offer_id}/accept', { params: { path: { trade_in_id: id, offer_id: o.id } } })))} /> : null}
          {o.status === 'accepted' && o.shop?.contact_phone ? <Button title={tt('market.call')} variant="secondary" onPress={() => void Linking.openURL(`tel:${o.shop!.contact_phone}`)} /> : null}
        </Card>
      ))}
      {live ? <Button title={tt('tradeIn.cancel')} variant="ghost" testID="cancel-trade-in" onPress={() => act.mutate(() => call(auth.client.POST('/v1/me/trade-ins/{trade_in_id}/cancel', { params: { path } })))} /> : null}
    </ScrollView>
  );
}
