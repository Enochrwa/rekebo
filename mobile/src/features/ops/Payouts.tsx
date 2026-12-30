import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Text } from 'react-native';
import { rwf } from '@/features/cheki/common';
import { day, Screen, useFleet } from '@/features/fleet/common';
import { call } from '@/lib/call';
import { Banner, Button, Card, ErrorBanner, Loading, Muted, RetryBlock, TextField } from '@/ui';

type Payout = components['schemas']['AgentPayoutOut'];

function Row({ row: r }: { row: Payout }) {
  const { t, auth, th } = useFleet();
  const qc = useQueryClient();
  const [reference, setReference] = useState('');
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSettled: () => void qc.invalidateQueries({ queryKey: ['admin', 'payouts'] }) });
  const params = { path: { payout_id: r.id } };
  return (
    <Card testID={`payout-${r.id}`}>
      <Text style={{ color: th.text, fontWeight: '700' }}>{`${r.agent_name || r.agent_phone || '—'} · ${rwf(r.amount)}`}</Text>
      <Muted>{`${t('payouts.shops', { count: r.shops })} · ${t(`payouts.status_${r.status}`)} · ${day(r.created_at)}`}</Muted>
      {r.agent_phone ? <Muted>{r.agent_phone}</Muted> : null}
      {act.error ? <ErrorBanner error={act.error} /> : null}
      {r.status === 'pending' ? <Button title={t('payouts.approve')} testID={`approve-${r.id}`} disabled={act.isPending} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/agent-payouts/{payout_id}/approve', { params })))} /> : null}
      {r.status === 'approved' ? (
        <>
          <TextField label={t('payouts.reference')} value={reference} onChangeText={setReference} testID={`ref-${r.id}`} />
          <Button title={t('payouts.markPaid')} testID={`paid-${r.id}`} disabled={reference.trim().length < 4 || act.isPending} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/agent-payouts/{payout_id}/paid', { params, body: { reference } })))} />
        </>
      ) : null}
      {r.status === 'pending' || r.status === 'approved' ? <Button variant="ghost" title={t('payouts.cancel')} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/agent-payouts/{payout_id}/cancel', { params })))} /> : null}
    </Card>
  );
}

export function AdminPayoutsScreen() {
  const { t, auth } = useFleet();
  const data = useQuery({ queryKey: ['admin', 'payouts'], queryFn: () => call(auth.client.GET('/v1/admin/agent-payouts')) });
  const d = data.data;
  return (
    <Screen>
      {data.isPending ? <Loading /> : null}
      {data.isError ? <RetryBlock error={data.error} hasCache={!!d} onRetry={() => void data.refetch()} /> : null}
      {d && !d.enabled ? <Banner kind="info">{t('payouts.off')}</Banner> : null}
      {d ? <Muted>{t('payouts.summary', { per: rwf(d.amount_per_shop), waiting: rwf(d.totals.accrued), batched: rwf(d.totals.batched), paid: rwf(d.totals.paid) })}</Muted> : null}
      {d && d.payouts.length === 0 ? <Muted>{t('payouts.none')}</Muted> : null}
      {d?.payouts.map((r) => <Row key={r.id} row={r} />)}
    </Screen>
  );
}

export function MyEarningsScreen() {
  const { t, auth, th } = useFleet();
  const data = useQuery({ queryKey: ['agent', 'earnings'], queryFn: () => call(auth.client.GET('/v1/agent/earnings')) });
  const d = data.data;
  return (
    <Screen>
      {data.isPending ? <Loading /> : null}
      {data.isError ? <RetryBlock error={data.error} hasCache={!!d} onRetry={() => void data.refetch()} /> : null}
      {d && !d.enabled ? <Banner kind="info">{t('payouts.off')}</Banner> : null}
      {d ? <Muted>{t('payouts.summary', { per: rwf(d.amount_per_shop), waiting: rwf(d.totals.accrued), batched: rwf(d.totals.batched), paid: rwf(d.totals.paid) })}</Muted> : null}
      {d?.earnings.map((e) => (
        <Card key={e.id}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{`${e.shop ?? '—'} · ${rwf(e.amount)}`}</Text>
          <Muted>{`${t(`payouts.earning_${e.status}`)} · ${day(e.accrued_at)}`}</Muted>
        </Card>
      ))}
      {d?.waiting.length ? <Muted>{t('payouts.notYet')}</Muted> : null}
      {d?.waiting.map((w, i) => <Card key={`${w.shop}-${i}`}><Muted>{`${w.shop} · ${t(`payouts.missing_${w.missing}`)}`}</Muted></Card>)}
    </Screen>
  );
}
