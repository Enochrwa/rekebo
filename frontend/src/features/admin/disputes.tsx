'use client';

import { DisputeMoney } from '@/features/billing/admin-money';
import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { CaseView } from '@/features/disputes/case-view';
import { dayLabel, loose, PROPOSALS, type CaseApi, type DisputeSummary, type StaffDispute } from '@/features/disputes/lib';
import { problemRef } from '@/lib/api-errors';

const FILTERS = ['active', 'mine', 'open', 'in_mediation', 'proposed', 'resolved'] as const;
const select = 'min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3 text-base';

function Metrics() {
  const tt = useTranslations('disputes.staff.metrics');
  const auth = useAuthManager();
  const q = useQuery({ queryKey: ['admin', 'dispute-metrics'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/metrics/disputes', { params: { query: { days: 30 } } })) });
  const m = q.data;
  if (!m) return null;
  return (
    <dl className="grid grid-cols-2 gap-2 text-center" aria-label={tt('title')}>
      {[
        [tt('opened'), m.opened], [tt('open'), m.open_now], [tt('overdue'), m.overdue],
        [tt('rate'), m.rate_percent === null || m.rate_percent === undefined ? '—' : `${m.rate_percent}%`],
        [tt('median'), m.median_resolution_hours === null || m.median_resolution_hours === undefined ? '—' : `${m.median_resolution_hours} h`],
        [tt('inTarget'), `${m.resolved_in_target}/${m.resolved}`],
      ].map(([label, value]) => <div key={String(label)} className="rounded-lg bg-gray-50 p-2"><dd className="text-lg font-bold">{value}</dd><dt className="text-xs text-gray-600">{label}</dt></div>)}
    </dl>
  );
}


/** The mediation queue: closest to its 7-day target first. */
export function AdminDisputes() {
  const tt = useTranslations('disputes');
  const auth = useAuthManager();
  const [status, setStatus] = useState<(typeof FILTERS)[number]>('active');
  const q = useQuery({ queryKey: ['admin', 'disputes', status], refetchInterval: 30_000, queryFn: async () => unwrap(await auth.client.GET('/v1/admin/disputes', { params: { query: { status } } })) as { items: DisputeSummary[] } });
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{tt('staff.queue')}</h1>
      <Metrics />
      <div className="flex gap-1 overflow-x-auto" role="tablist">
        {FILTERS.map((f) => <button key={f} role="tab" aria-selected={status === f} onClick={() => setStatus(f)} className={`min-h-12 shrink-0 rounded-lg px-3 text-sm ${status === f ? 'bg-teal-600 text-white' : 'bg-gray-100'}`}>{tt(`staff.filters.${f}`)}</button>)}
      </div>
      {q.isSuccess && q.data.items.length === 0 ? <p>{tt('none')}</p> : null}
      <ul className="space-y-2">
        {q.data?.items.map((d) => (
          <li key={d.id}>
            <Link href={`/admin/disputes/${d.id}`} className="block space-y-1 rounded-lg border border-gray-200 p-3">
              <span className="flex justify-between font-semibold"><span>#{d.public_code} · {d.shop_name}</span>{d.overdue ? <span className="text-danger">{tt('overdue')}</span> : null}</span>
              <span className="block text-sm text-gray-600">{tt(`reasons.${d.reason}`)} · {tt(`status.${d.status}`)} · {tt('due', { date: dayLabel(d.due_at) })}{d.mediator_assigned ? '' : ` · ${tt('staff.unassigned')}`}</span>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}

function Tools({ d, id }: { d: StaffDispute; id: string }) {
  const tt = useTranslations('disputes.staff');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [note, setNote] = useState('');
  const [toParties, setToParties] = useState(false);
  const [outcome, setOutcome] = useState<(typeof PROPOSALS)[number]>('shared');
  const [text, setText] = useState('');
  const run = useMutation({
    mutationFn: async (v: { path: string; body?: Record<string, unknown> }) => unwrap(await loose(auth.client).POST(`/v1/admin/disputes/{dispute_id}/${v.path}`, { params: { path: { dispute_id: id } }, ...(v.body ? { body: v.body } : {}) })) as StaffDispute,
    onSuccess: (data) => { qc.setQueryData(['admin', 'dispute', id], data); setNote(''); setText(''); },
  });
  const closed = d.status === 'resolved' || d.status === 'withdrawn';
  if (closed) return null;
  if (!d.mediator_is_me) return <Button loading={run.isPending} onClick={() => run.mutate({ path: 'claim' })}>{tt('claim')}</Button>;
  return (
    <div className="space-y-4 border-t pt-4">
      <p className="text-xs text-gray-600">{tt('customerHint', { kind: tt(`kind.${d.customer_hint}`) })}</p>
      <div className="space-y-2">
        <label className="block text-sm font-medium" htmlFor="staff-note">{tt('note')}</label>
        <textarea id="staff-note" className="min-h-20 w-full rounded-lg border border-gray-300 p-3" maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
        <label className="flex min-h-12 items-center gap-3 text-sm"><input type="checkbox" checked={toParties} onChange={(e) => setToParties(e.target.checked)} /> {tt('toParties')}</label>
        <Button variant="secondary" disabled={note.trim().length < 2} loading={run.isPending} onClick={() => run.mutate({ path: 'notes', body: { body: note.trim(), to_parties: toParties } })}>{tt('addNote')}</Button>
      </div>
      <div className="space-y-2">
        <label className="block text-sm font-medium" htmlFor="staff-outcome">{tt('outcome')}</label>
        <select id="staff-outcome" className={select} value={outcome} onChange={(e) => setOutcome(e.target.value as typeof outcome)}>{PROPOSALS.map((o) => <option key={o} value={o}>{tr(`disputes.outcome.${o}`)}</option>)}</select>
        <label className="block text-sm font-medium" htmlFor="staff-text">{tt('explain')}</label>
        <textarea id="staff-text" className="min-h-24 w-full rounded-lg border border-gray-300 p-3" maxLength={800} value={text} onChange={(e) => setText(e.target.value)} />
        <Button disabled={text.trim().length < 10 || d.status === 'open'} loading={run.isPending} onClick={() => run.mutate({ path: 'propose', body: { outcome, note: text.trim() } })}>{tt('propose')}</Button>
        <Button variant="danger" disabled={text.trim().length < 10 || d.status === 'open'} loading={run.isPending} onClick={() => run.mutate({ path: 'decide', body: { outcome, note: text.trim() } })}>{tt('decide')}</Button>
      </div>
      {run.error ? <Alert kind="error">{tr(problemRef(run.error).key as never)}</Alert> : null}
    </div>
  );
}

export function AdminDisputeDetail({ disputeId }: { disputeId: string }) {
  const tt = useTranslations('disputes');
  const auth = useAuthManager();
  const key = ['admin', 'dispute', disputeId];
  const api: CaseApi = {
    load: async () => unwrap(await loose(auth.client).GET('/v1/admin/disputes/{dispute_id}', { params: { path: { dispute_id: disputeId } } })) as StaffDispute,
    act: async () => { throw new Error('staff acts through the tools below'); },
  };
  return (
    <main className="space-y-4 p-4 pb-16">
      <Link href="/admin/disputes" className="inline-flex min-h-12 items-center text-teal-700">← {tt('back')}</Link>
      <CaseView queryKey={key} api={api} extra={(d) => <Tools d={d as StaffDispute} id={disputeId} />} />
      <DisputeMoney disputeId={disputeId} />
    </main>
  );
}
