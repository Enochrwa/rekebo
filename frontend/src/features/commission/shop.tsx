'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';
import { rate, thisMonth } from './lib';

export const INPUT = 'mt-1 min-h-12 w-full rounded-lg border border-gray-300 px-3';
const day = (iso: string) => new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(iso));
const REASONS = ['own_customer', 'walk_in', 'repeat_customer', 'other'] as const;

export function Problem({ error }: { error: unknown }) {
  const tr = useTranslations();
  return error ? <Alert kind="error">{tr(problemRef(error).key as never)}</Alert> : null;
}

export function download(filename: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** The terms and, for the owner, the button that accepts exactly what is shown. */
export function CommissionTerms({ businessId }: { businessId: string }) {
  const tt = useTranslations('commission');
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId };
  const query = useQuery({
    queryKey: ['commission', 'terms', businessId],
    retry: false,
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/commission', { params: { path } })),
  });
  const accept = useMutation({
    mutationFn: async () => {
      const v = query.data!;
      unwrap(await auth.client.POST('/v1/businesses/{business_id}/commission/accept', { params: { path }, body: { version: v.version, rate_bps: v.rate_bps } }));
    },
    onSuccess: () => Promise.all([qc.invalidateQueries({ queryKey: ['commission'] }), qc.invalidateQueries({ queryKey: ['deposits'] })]),
  });
  const v = query.data;
  if (!v?.enabled) return null;
  return (
    <section aria-labelledby="com-h" className="space-y-2 rounded-lg border border-gray-200 p-3">
      <h2 id="com-h" className="font-semibold">{tt('title')}</h2>
      <p className="text-sm">{tt('terms', { rate: rate(v.rate_bps) })}</p>
      <Problem error={accept.error} />
      {v.accepted && v.accepted_at ? <p className="text-sm text-teal-800">{tt('accepted', { date: day(v.accepted_at) })}</p> : null}
      {v.can_accept ? <Button loading={accept.isPending} onClick={() => accept.mutate()}>{tt('accept', { rate: rate(v.rate_bps) })}</Button> : null}
      {!v.accepted && !v.can_accept ? <p className="text-sm text-gray-600">{tt('ownerOnly')}</p> : null}
    </section>
  );
}

/** On one repair: was commission taken, and "this was my own customer". */
export function TicketCommission({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const tt = useTranslations('commission');
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId, ticket_id: ticketId };
  const key = ['commission', 'ticket', ticketId];
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<(typeof REASONS)[number]>('own_customer');
  const [note, setNote] = useState('');
  const query = useQuery({
    queryKey: key,
    retry: false, // technicians and cashiers may not see money
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/tickets/{ticket_id}/commission', { params: { path } })),
  });
  const send = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/commission/challenge', { params: { path }, body: { reason, note: note.trim() } })),
    onSuccess: async (data) => { qc.setQueryData(key, data); setOpen(false); setNote(''); },
  });
  const v = query.data;
  if (!v || (!v.rate_bps && !v.charged && !v.review && !v.can_challenge)) return null;
  return (
    <section aria-labelledby="tcom-h" className="space-y-2">
      <h2 id="tcom-h" className="font-semibold">{tt('title')}</h2>
      <p className="text-sm">{v.rate_bps ? tt('rateLine', { rate: rate(v.rate_bps) }) : tt('none')}</p>
      {v.charged ? <p className="text-sm">{tt('taken', { amount: money(v.charged, 'RWF') })}</p> : null}
      {v.review ? <p className="text-sm font-medium" aria-live="polite">{tt(`status.${v.review.status}`)}</p> : null}
      {v.review?.decision_note ? <p className="text-sm text-gray-600">{v.review.decision_note}</p> : null}
      {v.terms_required ? <CommissionTerms businessId={businessId} /> : null}
      {v.can_challenge && !open ? <Button variant="ghost" onClick={() => setOpen(true)}>{tt('challenge')}</Button> : null}
      {v.can_challenge && open ? (
        <div className="space-y-2 rounded-lg bg-gray-50 p-3">
          <p className="text-sm">{tt('challengeHelp')}</p>
          <label className="block text-sm font-medium">{tt('reasonLabel')}
            <select value={reason} onChange={(e) => setReason(e.target.value as (typeof REASONS)[number])} className={INPUT}>
              {REASONS.map((r) => <option key={r} value={r}>{tt(`reason.${r}`)}</option>)}
            </select>
          </label>
          <label className="block text-sm font-medium">{tt('note')}
            <textarea value={note} maxLength={300} rows={3} onChange={(e) => setNote(e.target.value)} className={`${INPUT} py-2`} />
          </label>
          <Problem error={send.error} />
          <Button loading={send.isPending} disabled={note.trim().length < 10} onClick={() => send.mutate()}>{tt('send')}</Button>
        </div>
      ) : null}
    </section>
  );
}

export function Payouts({ businessId }: { businessId: string }) {
  const tt = useTranslations('commission');
  const auth = useAuthManager();
  const [month, setMonth] = useState(thisMonth);
  const params = { path: { business_id: businessId }, query: { month } };
  const report = useQuery({
    queryKey: ['commission', 'payouts', businessId, month],
    enabled: /^\d{4}-\d{2}$/.test(month),
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/payouts', { params })),
  });
  const csv = useMutation({
    mutationFn: async () => {
      const out = unwrap(await auth.client.GET('/v1/businesses/{business_id}/payouts/export', { params }));
      download(out.filename, out.csv);
    },
  });
  const v = report.data;
  const totals = v
    ? ([['gross', v.totals.gross], ['commission', v.totals.commission], ['returned', v.totals.rebated], ['net', v.totals.net], ['refunded', v.totals.refunded]] as const)
    : [];
  return (
    <main className="space-y-4 p-6">
      <h2 className="text-xl font-bold">{tt('payouts')}</h2>
      <CommissionTerms businessId={businessId} />
      <label className="block text-sm font-medium">{tt('month')}
        <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} className={INPUT} />
      </label>
      <Problem error={report.error ?? csv.error} />
      {v ? (
        <>
          <dl className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-5">
            {totals.map(([label, amount]) => (
              <div key={label}><dt className="text-gray-600">{tt(label)}</dt><dd className="font-semibold">{money(amount, v.currency)}</dd></div>
            ))}
          </dl>
          {v.lines.length === 0 ? <p className="text-sm text-gray-600">{tt('noLines')}</p> : null}
          <ul className="space-y-2">
            {v.lines.map((l) => (
              <li key={l.reference} className="rounded-lg border border-gray-200 p-3 text-sm">
                <p className="font-semibold">{tt(l.kind)} · {money(l.kind === 'release' ? l.net : l.amount, v.currency)}</p>
                <p>{day(l.at)} · {l.deposit_reference} · {l.reference}</p>
                {l.commission ? <p>{money(l.amount, v.currency)} − {money(l.commission, v.currency)} ({rate(l.rate_bps)})</p> : null}
              </li>
            ))}
          </ul>
          <Button variant="secondary" loading={csv.isPending} onClick={() => csv.mutate()}>{tt('download')}</Button>
          <p className="text-xs text-gray-500">{tt('notInvoice')}</p>
        </>
      ) : null}
    </main>
  );
}
