'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { DepositSummary } from '@/features/deposits/deposits';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';

const INPUT = 'mt-1 min-h-12 w-full rounded-lg border border-gray-300 px-3';
const KEY = ['admin', 'money'];

function Problem({ error }: { error: unknown }) {
  const tr = useTranslations();
  return error ? <Alert kind="error">{tr(problemRef(error).key as never)}</Alert> : null;
}

function useAct() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: () => qc.invalidateQueries({ queryKey: ['admin'] }) });
}

function Exceptions() {
  const tt = useTranslations('deposits.admin');
  const auth = useAuthManager();
  const act = useAct();
  const rows = useQuery({ queryKey: [...KEY, 'exceptions'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/deposits/exceptions')) });
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">{tt('title')}</h2>
      <Problem error={rows.error ?? act.error} />
      {rows.data?.length === 0 ? <p className="text-sm text-gray-600">{tt('empty')}</p> : null}
      <ul className="space-y-2">
        {rows.data?.map((r) => (
          <li key={r.transfer_id ?? r.deposit_reference} className="space-y-2 rounded-lg border border-gray-200 p-3">
            <p className="font-semibold">{r.business_name} · {r.deposit_reference} · {money(r.amount, r.currency)}</p>
            <p className="text-sm">{tt(r.kind)}</p>
            {r.transfer_id ? (
              <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/transfers/{transfer_id}/retry', { params: { path: { transfer_id: r.transfer_id! } } })))}>{tt('retry')}</Button>
            ) : (
              <Link className="underline" href={`/admin/disputes/${r.dispute_id}`}>{tt('openCase')}</Link>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Books() {
  const tt = useTranslations('deposits.books');
  const auth = useAuthManager();
  const rows = useQuery({ queryKey: [...KEY, 'books'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/books')) });
  const wrong = rows.data?.filter((r) => !r.ok) ?? [];
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">{tt('title')}</h2>
      <Problem error={rows.error} />
      {rows.data && !wrong.length ? <p className="text-sm text-teal-800">{tt('ok')}</p> : null}
      {wrong.map((r) => <Alert key={r.check} kind="error">{tt('mismatch', { check: r.check, expected: r.expected, actual: r.actual })}</Alert>)}
    </section>
  );
}

function Reconciliation() {
  const tt = useTranslations('deposits.recon');
  const auth = useAuthManager();
  const act = useAct();
  const today = new Date().toISOString().slice(0, 10);
  const [from, setFrom] = useState(today);
  const [to, setTo] = useState(today);
  const [csv, setCsv] = useState('');
  const [runId, setRunId] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const runs = useQuery({ queryKey: [...KEY, 'runs'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/reconciliations')) });
  const shown = runId ?? runs.data?.[0]?.id;
  const run = useQuery({
    queryKey: [...KEY, 'run', shown],
    enabled: !!shown,
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/reconciliations/{run_id}', { params: { path: { run_id: shown! } } })),
  });
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">{tt('title')}</h2>
      <div className="grid grid-cols-2 gap-2">
        <label className="block text-sm font-medium">{tt('from')}<input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className={INPUT} /></label>
        <label className="block text-sm font-medium">{tt('to')}<input type="date" value={to} onChange={(e) => setTo(e.target.value)} className={INPUT} /></label>
      </div>
      <label className="block text-sm font-medium">{tt('help')}<textarea rows={4} value={csv} onChange={(e) => setCsv(e.target.value)} className={`${INPUT} font-mono text-xs`} /></label>
      <Problem error={act.error ?? runs.error} />
      <Button loading={act.isPending} disabled={!csv.trim()} onClick={() => act.mutate(async () => setRunId(unwrap(await auth.client.POST('/v1/admin/billing/reconciliations', { body: { period_from: from, period_to: to, csv } })).id))}>{tt('run')}</Button>
      {run.data?.items ? (
        <div className="space-y-2">
          <p className="text-sm font-semibold">{run.data.period_from} → {run.data.period_to} · {tt('summary', { matched: run.data.matched, open: run.data.open_issues })}</p>
          <label className="block text-sm font-medium">{tt('note')}<input value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} className={INPUT} /></label>
          <ul className="space-y-2">
            {run.data.items.map((i) => (
              <li key={i.id} className="space-y-1 rounded-lg border border-gray-200 p-3 text-sm">
                <p className="break-all font-semibold">{i.reference} · {tt(`issue.${i.issue}` as never)}</p>
                {i.ours !== null ? <p>{tt('ours', { value: i.ours })}</p> : null}
                {i.theirs !== null ? <p>{tt('theirs', { value: i.theirs })}</p> : null}
                {i.resolved_at ? <p className="text-gray-600">{i.note}</p> : (
                  <Button variant="secondary" disabled={note.trim().length < 3} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/reconciliation-items/{item_id}/resolve', { params: { path: { item_id: i.id } }, body: { note: note.trim() } })))}>{tt('close')}</Button>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

export function AdminMoney() {
  return (
    <>
      <Exceptions />
      <Books />
      <Reconciliation />
    </>
  );
}

/** On a staff case page: share out whatever is still on hold. */
export function DisputeMoney({ disputeId }: { disputeId: string }) {
  const tt = useTranslations('deposits.admin');
  const auth = useAuthManager();
  const act = useAct();
  const [refund, setRefund] = useState('');
  const query = useQuery({
    queryKey: [...KEY, 'settlement', disputeId],
    retry: false, // mediators without billing rights do not see this
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin/disputes/{dispute_id}/settlement', { params: { path: { dispute_id: disputeId } } })),
  });
  const v = query.data;
  if (!v?.items?.length) return null;
  return (
    <section className="space-y-2 rounded-lg border border-gray-200 p-3">
      <h2 className="font-semibold">{tt('settleTitle')} · {money(v.held, v.currency)}</h2>
      <ul className="space-y-2">{v.items.map((d) => <li key={d.id}><DepositSummary d={d} /></li>)}</ul>
      <Problem error={act.error} />
      {v.can_settle ? (
        <>
          <p className="text-sm">{tt('settleHelp')}</p>
          <label className="block text-sm font-medium">{tt('refundToCustomer')}<input inputMode="numeric" value={refund} onChange={(e) => setRefund(e.target.value.replace(/\D/g, ''))} className={INPUT} /></label>
          <Button loading={act.isPending} disabled={refund === '' || Number(refund) > v.held} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/disputes/{dispute_id}/settlement', { params: { path: { dispute_id: disputeId } }, body: { refund_amount: Number(refund) } })))}>{tt('settle')}</Button>
        </>
      ) : v.status !== 'resolved' && v.held > 0 ? <p className="text-sm text-gray-600">{tt('decideFirst')}</p> : null}
    </section>
  );
}
