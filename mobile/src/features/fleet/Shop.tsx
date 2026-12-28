import type { components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Text } from 'react-native';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { push } from '@/lib/nav';
import { Banner, Button, Card, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField } from '@/ui';
import { Choice, day, deviceName, digits, Screen, useFleet } from './common';

export type ShopRequest = components['schemas']['ShopFleetRequestOut'];
const VIEWS = ['open', 'answered', 'won'] as const;

export function ShopFleetScreen({ businessId }: { businessId: string }) {
  const { t, lang, auth, th } = useFleet();
  const router = useRouter();
  const [view, setView] = useState<(typeof VIEWS)[number]>('open');
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'fleet', view, lang],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/fleet-requests', { params: { path: { business_id: businessId }, query: { view, lang, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <Screen>
      <Choice label={t('fleet.shop.title')} testID="view" value={view} onChange={setView} options={VIEWS.map((v) => ({ value: v, label: t(`fleet.shop.${v}`) }))} />
      {list.data?.pages[0]?.can_quote === false ? <Banner kind="info">{t('fleet.shop.verify')}</Banner> : null}
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={t('fleet.shop.empty')} /> : null}
      {items.map((r) => (
        <Card key={r.id} label={r.title} testID={`shop-request-${r.id}`} onPress={() => push(router, `/biz/${businessId}/fleet/${r.id}`)}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{r.title}</Text>
          <Muted>{`${t('fleet.shop.from', { kind: t(`fleet.kinds.${r.organisation_kind}`), district: r.district_name ?? '' })} · ${t('fleet.requests.devices', { count: r.lines.length })}`}</Muted>
          {r.my_quote ? <Muted>{t('fleet.shop.yours', { amount: money(r.my_quote.total, r.my_quote.currency) })}</Muted> : null}
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('fleet.devices.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </Screen>
  );
}

export function ShopFleetRequestScreen({ businessId, requestId }: { businessId: string; requestId: string }) {
  const { lang, auth } = useFleet();
  const shop = useQuery({ queryKey: ['biz', businessId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}', { params: { path: { business_id: businessId } } })) });
  const q = useQuery({ queryKey: ['biz', businessId, 'fleet', 'one', requestId, lang], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/fleet-requests/{request_id}', { params: { path: { business_id: businessId, request_id: requestId }, query: { lang } } })) });
  const role = shop.data?.my_role;
  return (
    <Screen>
      {q.isPending ? <Loading /> : null}
      {q.isError ? <RetryBlock error={q.error} hasCache={!!q.data} onRetry={() => void q.refetch()} /> : null}
      {q.data ? <ShopRequestBody key={q.data.my_quote?.id ?? 'new'} businessId={businessId} request={q.data} manage={role === 'owner' || role === 'manager'} /> : null}
    </Screen>
  );
}

export function ShopRequestBody({ businessId, request: r, manage }: { businessId: string; request: ShopRequest; manage: boolean }) {
  const { t, lang, auth, th } = useFleet();
  const qc = useQueryClient();
  const mine = r.my_quote;
  const [amounts, setAmounts] = useState<Record<string, string>>(() => Object.fromEntries((mine?.lines ?? []).map((l) => [l.line_id, l.amount ? String(l.amount) : ''])));
  const [days, setDays] = useState(String(mine?.days ?? 7));
  const [warranty, setWarranty] = useState(String(mine?.warranty_days ?? 30));
  const [note, setNote] = useState(mine?.note ?? '');
  const [notes, setNotes] = useState<Record<string, string>>({});
  const path = { business_id: businessId, request_id: r.id };
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: () => void qc.invalidateQueries({ queryKey: ['biz', businessId, 'fleet'] }) });
  const quoting = manage && r.status === 'open';
  const won = r.status === 'awarded' && mine?.status === 'accepted';
  const total = r.lines.reduce((sum, l) => sum + Number(amounts[l.id] ?? 0), 0);
  const send = () => {
    const lines = r.lines.map((l) => ({ line_id: l.id, amount: Number(amounts[l.id] ?? 0) || null }));
    act.mutate(() => call(auth.client.PUT('/v1/businesses/{business_id}/fleet-requests/{request_id}/quote', { params: { path, query: { lang } }, body: { lines, days: Number(days), warranty_days: Number(warranty), note } })));
  };
  return (
    <>
      <Heading>{r.title}</Heading>
      <Muted>{`${t('fleet.shop.from', { kind: t(`fleet.kinds.${r.organisation_kind}`), district: r.district_name ?? '' })} · ${t(`fleet.requests.status.${r.status}`)}${r.status === 'open' ? ` · ${t('fleet.requests.until', { date: day(r.expires_at) })}` : ''}`}</Muted>
      {r.note ? <Text style={{ color: th.text }}>{r.note}</Text> : null}
      {r.organisation_name && r.organisation_phone ? <Banner kind="success">{t('fleet.requests.contact', { name: r.organisation_name, phone: r.organisation_phone })}</Banner> : null}
      {mine ? <Text style={{ color: th.text, fontWeight: '600' }}>{t('fleet.shop.yours', { amount: money(mine.total, mine.currency) })}</Text> : null}
      {quoting ? <Muted>{t('fleet.shop.leaveEmpty')}</Muted> : null}
      {act.error ? <ErrorBanner error={act.error} /> : null}
      {r.lines.map((l) => (
        <Card key={l.id}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{deviceName(l)}</Text>
          <Text style={{ color: th.text }}>{l.problem}</Text>
          {mine?.status !== 'accepted' ? null : <Muted>{t(`fleet.requests.lineStatus.${l.status}`)}</Muted>}
          {quoting ? <TextField label={t('fleet.shop.amount')} value={amounts[l.id] ?? ''} onChangeText={(v) => setAmounts((now) => ({ ...now, [l.id]: digits(v) }))} keyboardType="number-pad" maxLength={9} testID={`amount-${l.id}`} /> : null}
          {won && l.status === 'pending' ? (
            <>
              <TextField label={t('fleet.shop.workNote')} value={notes[l.id] ?? ''} onChangeText={(v) => setNotes((now) => ({ ...now, [l.id]: v }))} maxLength={300} />
              {(['done', 'unrepairable'] as const).map((outcome) => (
                <Button key={outcome} title={t(`fleet.shop.${outcome}`)} variant={outcome === 'done' ? 'primary' : 'ghost'} testID={`${outcome}-${l.id}`} onPress={() => act.mutate(() => call(auth.client.POST('/v1/businesses/{business_id}/fleet-requests/{request_id}/lines/{line_id}', { params: { path: { ...path, line_id: l.id }, query: { lang } }, body: { outcome, note: notes[l.id] ?? '' } })))} />
              ))}
            </>
          ) : null}
        </Card>
      ))}
      {quoting ? (
        <>
          <TextField label={t('fleet.shop.days')} value={days} onChangeText={(v) => setDays(digits(v))} keyboardType="number-pad" />
          <TextField label={t('fleet.shop.warranty')} value={warranty} onChangeText={(v) => setWarranty(digits(v))} keyboardType="number-pad" />
          <TextField label={t('fleet.shop.note')} value={note} onChangeText={setNote} multiline maxLength={500} />
          <Text style={{ color: th.text, fontWeight: '700' }}>{t('fleet.shop.total', { amount: money(total, 'RWF') })}</Text>
          <Button title={t(mine ? 'fleet.shop.change' : 'fleet.shop.send')} testID="send-quote" loading={act.isPending} disabled={!total || !Number(days)} onPress={send} />
          {mine ? <Button title={t('fleet.shop.withdraw')} variant="ghost" onPress={() => act.mutate(() => call(auth.client.DELETE('/v1/businesses/{business_id}/fleet-requests/{request_id}/quote', { params: { path } })))} /> : null}
        </>
      ) : null}
    </>
  );
}
