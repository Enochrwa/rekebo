'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';

type Row = components['schemas']['AdminPaymentOut'];

function Item({ row }: { row: Row }) {
  const tt = useTranslations('billing.admin.online');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [ref, setRef] = useState('');
  const act = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'billing'] }) });
  const path = { payment_id: row.id };
  const resolve = (action: 'apply' | 'refunded') =>
    act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/payments/{payment_id}/resolve', { params: { path }, body: { action, refund_ref: action === 'refunded' ? ref.trim() : null } })));
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3">
      <p className="font-semibold">{row.business_name} · {row.reference} · {money(row.amount, row.currency)}</p>
      {row.provider_ref ? <p className="break-all text-xs text-gray-600">{tt('providerRef', { ref: row.provider_ref })}</p> : null}
      {act.error ? <Alert kind="error">{tr(problemRef(act.error).key as never)}</Alert> : null}
      {row.status === 'review' ? (
        <>
          <p className="text-sm">{tt(`reason.${row.review_reason}` as never)}</p>
          {row.received !== null ? <p className="text-sm">{tt('received', { amount: money(row.received, row.currency), invoice: row.invoice_reference })}</p> : null}
          {row.resolution ? null : (
            <>
              <Button variant="secondary" loading={act.isPending} onClick={() => resolve('apply')}>{tt('apply')}</Button>
              <label className="block text-sm font-medium">{tt('refundRef')}<input value={ref} onChange={(e) => setRef(e.target.value)} maxLength={40} className="mt-1 min-h-12 w-full rounded-lg border border-gray-300 px-3" /></label>
              <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/payments/{payment_id}/refund', { params: { path } })))}>{tr('deposits.admin.refundViaProvider')}</Button>
              <Button variant="danger" disabled={ref.trim().length < 4} loading={act.isPending} onClick={() => resolve('refunded')}>{tt('refunded')}</Button>
            </>
          )}
        </>
      ) : (
        <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/payments/{payment_id}/check', { params: { path } })))}>{tt('check')}</Button>
      )}
    </li>
  );
}

function Queue({ status, title, empty }: { status: 'review' | 'pending'; title: string; empty: string }) {
  const auth = useAuthManager();
  const tr = useTranslations();
  const rows = useQuery({ queryKey: ['admin', 'billing', 'online', status], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/payments', { params: { query: { status } } })) });
  // A resolved review keeps its status for the record; only open ones are work.
  const open = rows.data?.filter((r) => !r.resolution);
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">{title}</h2>
      {rows.error ? <Alert kind="error">{tr(problemRef(rows.error).key as never)}</Alert> : null}
      {open?.length === 0 ? <p className="text-sm text-gray-600">{empty}</p> : null}
      <ul className="space-y-2">{open?.map((r) => <Item key={r.id} row={r} />)}</ul>
    </section>
  );
}

export function OnlinePayments() {
  const tt = useTranslations('billing.admin.online');
  return (
    <>
      <Queue status="review" title={tt('review')} empty={tt('reviewEmpty')} />
      <Queue status="pending" title={tt('pending')} empty={tt('pendingEmpty')} />
    </>
  );
}
