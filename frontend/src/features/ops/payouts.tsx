'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { rwf } from '@/features/cheki/common';
import { card, day } from '@/features/fleet/common';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { saveCsv } from './csv';

type Payout = components['schemas']['AgentPayoutOut'];

function useAct() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSettled: () => void qc.invalidateQueries({ queryKey: ['admin', 'payouts'] }) });
}

function Row({ row: r }: { row: Payout }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const act = useAct();
  const [reference, setReference] = useState('');
  const params = { path: { payout_id: r.id } };
  return (
    <li className={card}>
      <p className="font-semibold">{r.agent_name || r.agent_phone || '—'} · {rwf(r.amount)}</p>
      <p className="text-sm text-gray-600">{t('payouts.shops', { count: r.shops })} · {t(`payouts.status_${r.status}`)} · {day(r.created_at)}{r.reference ? ` · ${r.reference}` : ''}</p>
      {r.agent_phone ? <p className="text-sm">{r.agent_phone}</p> : null}
      <Problem error={act.error} />
      {r.status === 'pending' ? <Button loading={act.isPending} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/agent-payouts/{payout_id}/approve', { params })))}>{t('payouts.approve')}</Button> : null}
      {r.status === 'approved' ? (
        <>
          <label className={fieldLabel}>{t('payouts.reference')}<input className={field} minLength={4} maxLength={40} value={reference} onChange={(e) => setReference(e.target.value)} /></label>
          <Button loading={act.isPending} disabled={reference.trim().length < 4} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/agent-payouts/{payout_id}/paid', { params, body: { reference } })))}>{t('payouts.markPaid')}</Button>
        </>
      ) : null}
      {r.status === 'pending' || r.status === 'approved' ? <Button variant="ghost" onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/agent-payouts/{payout_id}/cancel', { params })))}>{t('payouts.cancel')}</Button> : null}
    </li>
  );
}

export function AdminPayouts() {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const act = useAct();
  const data = useQuery({ queryKey: ['admin', 'payouts'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/agent-payouts')) });
  const d = data.data;
  return (
    <div className="space-y-3">
      <Problem error={data.error ?? act.error} />
      {d && !d.enabled ? <Alert kind="info">{t('payouts.off')}</Alert> : null}
      {d ? <p className="text-sm">{t('payouts.summary', { per: rwf(d.amount_per_shop), waiting: rwf(d.totals.accrued), batched: rwf(d.totals.batched), paid: rwf(d.totals.paid) })}</p> : null}
      <Button loading={act.isPending} disabled={!d?.enabled} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/agent-payouts/run')))}>{t('payouts.run')}</Button>
      <Button variant="ghost" disabled={!d?.payouts.some((p) => p.status === 'approved')} onClick={() => act.mutate(async () => saveCsv('rekebo-agent-payouts.csv', unwrap(await auth.client.GET('/v1/admin/agent-payouts/export', { parseAs: 'text' }))))}>{t('payouts.export')}</Button>
      {d && d.payouts.length === 0 ? <p className="text-sm text-gray-600">{t('payouts.none')}</p> : null}
      <ul className="space-y-2">{d?.payouts.map((r) => <Row key={r.id} row={r} />)}</ul>
    </div>
  );
}

export function MyEarnings() {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const data = useQuery({ queryKey: ['agent', 'earnings'], queryFn: async () => unwrap(await auth.client.GET('/v1/agent/earnings')) });
  const d = data.data;
  return (
    <div className="space-y-3">
      <Problem error={data.error} />
      {d && !d.enabled ? <Alert kind="info">{t('payouts.off')}</Alert> : null}
      {d ? (
        <>
          <p className="text-sm">{t('payouts.summary', { per: rwf(d.amount_per_shop), waiting: rwf(d.totals.accrued), batched: rwf(d.totals.batched), paid: rwf(d.totals.paid) })}</p>
          {d.earnings.length === 0 ? <p className="text-sm text-gray-600">{t('payouts.none')}</p> : null}
          <ul className="space-y-2">{d.earnings.map((e) => <li key={e.id} className={card}><p className="font-semibold">{e.shop ?? '—'} · {rwf(e.amount)}</p><p className="text-sm text-gray-600">{t(`payouts.earning_${e.status}`)} · {day(e.accrued_at)}</p></li>)}</ul>
          {d.waiting.length ? <h2 className="font-semibold">{t('payouts.notYet')}</h2> : null}
          <ul className="space-y-2">{d.waiting.map((w, i) => <li key={`${w.shop}-${i}`} className={card}><p className="font-semibold">{w.shop}</p><p className="text-sm text-gray-600">{t(`payouts.missing_${w.missing}`)}</p></li>)}</ul>
        </>
      ) : null}
    </div>
  );
}
