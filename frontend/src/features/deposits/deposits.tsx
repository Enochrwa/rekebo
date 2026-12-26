'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { cut, rate } from '@/features/commission/lib';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';

type Deposit = components['schemas']['DepositOut'];
type Milestone = Deposit['milestone'];

const BUSY: Deposit['state'][] = ['paying', 'releasing', 'refunding'];
const INPUT = 'mt-1 min-h-12 w-full rounded-lg border border-gray-300 px-3';
const when = (iso: string) => new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));

/** One key per distinct action, kept until it succeeds, so a retry never moves money twice. */
function useKeys() {
  const keys = useRef(new Map<string, string>());
  return {
    key: (what: string) => keys.current.get(what) ?? keys.current.set(what, crypto.randomUUID()).get(what)!,
    done: (what: string) => keys.current.delete(what),
  };
}

function Problem({ error }: { error: unknown }) {
  const tr = useTranslations();
  return error ? <Alert kind="error">{tr(problemRef(error).key as never)}</Alert> : null;
}

export function DepositSummary({ d }: { d: Deposit }) {
  const tt = useTranslations('deposits');
  const tc = useTranslations('commission');
  return (
    <>
      <p className="font-semibold">{tt(`milestone.${d.milestone}`)} · {money(d.amount, d.currency)}</p>
      <p className="text-sm" aria-live="polite">{tt(`state.${d.state}`)}</p>
      {d.note ? <p className="text-sm text-gray-600">{d.note}</p> : null}
      {d.held > 0 && d.held !== d.amount ? <p className="text-sm">{tt('stillHeld', { amount: money(d.held, d.currency) })}</p> : null}
      {d.released_amount > 0 ? <p className="text-sm">{tt('toShop', { amount: money(d.released_amount, d.currency) })}</p> : null}
      {d.refunded_amount > 0 ? <p className="text-sm">{tt('returned', { amount: money(d.refunded_amount, d.currency) })}</p> : null}
      {d.commission_charged ? <p className="text-sm">{tc('taken', { amount: money(d.commission_charged, d.currency) })}</p> : null}
      <p className="text-xs text-gray-500">{d.reference}</p>
    </>
  );
}

/** The customer's side: approve a prompt, see what is held, and let it go early. */
function CustomerDeposit({ d, refresh }: { d: Deposit; refresh: () => Promise<unknown> }) {
  const tt = useTranslations('deposits');
  const auth = useAuthManager();
  const keys = useKeys();
  const [phone, setPhone] = useState('');
  const [sure, setSure] = useState(false);
  const path = { deposit_id: d.id };

  const act = useMutation({
    mutationFn: async (action: 'pay' | 'release') => {
      const what = `${action}:${d.id}:${action === 'pay' ? phone.trim() : ''}`;
      const params = { path, header: { 'Idempotency-Key': keys.key(what) } };
      const out =
        action === 'pay'
          ? await auth.client.POST('/v1/me/deposits/{deposit_id}/pay', { params, body: { phone: phone.trim() || null } })
          : await auth.client.POST('/v1/me/deposits/{deposit_id}/release', { params });
      unwrap(out);
      keys.done(what);
    },
    onSuccess: async () => { setSure(false); await refresh(); },
  });
  const check = useQuery({
    queryKey: ['deposit', d.id, 'check'],
    enabled: d.state === 'paying',
    refetchInterval: 4000,
    queryFn: async () => {
      const now = unwrap(await auth.client.POST('/v1/me/deposits/{deposit_id}/check', { params: { path } }));
      if (now.state !== 'paying') await refresh();
      return now;
    },
  });

  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3">
      <DepositSummary d={d} />
      <Problem error={act.error ?? check.error} />
      {d.failure_code ? <Alert kind="error">{tt(`failed.${d.failure_code}` as never)}</Alert> : null}
      {d.state === 'paying' ? <Button variant="secondary" loading={check.isFetching} onClick={() => void check.refetch()}>{tt('checkNow')}</Button> : null}
      {d.can_pay ? (
        <div className="space-y-2">
          <label className="block text-sm font-medium">{tt('phone')}
            <input type="tel" inputMode="tel" autoComplete="tel" maxLength={32} value={phone} onChange={(e) => setPhone(e.target.value)} className={INPUT} />
          </label>
          <Button loading={act.isPending} onClick={() => act.mutate('pay')}>{tt('pay', { amount: money(d.amount, d.currency) })}</Button>
        </div>
      ) : null}
      {d.state === 'held' && d.release_due_at ? <p className="text-sm">{tt('releaseAt', { date: when(d.release_due_at) })}</p> : null}
      {d.can_release ? (
        sure ? (
          <div className="space-y-2">
            <p className="text-sm">{tt('releaseSure', { amount: money(d.held, d.currency) })}</p>
            <Button loading={act.isPending} onClick={() => act.mutate('release')}>{tt('confirmRelease')}</Button>
          </div>
        ) : (
          <Button variant="secondary" onClick={() => setSure(true)}>{tt('release')}</Button>
        )
      ) : null}
    </li>
  );
}

export function CustomerDeposits({ ticketId }: { ticketId: string }) {
  const tt = useTranslations('deposits');
  const auth = useAuthManager();
  const qc = useQueryClient();
  const key = ['deposits', 'mine', ticketId];
  const query = useQuery({
    queryKey: key,
    refetchInterval: (q) => (q.state.data?.items?.some((d) => BUSY.includes(d.state)) ? 5000 : 30_000),
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/tickets/{ticket_id}/deposits', { params: { path: { ticket_id: ticketId } } })),
  });
  if (query.error) return <Problem error={query.error} />;
  const items = query.data?.items?.filter((d) => d.state !== 'cancelled') ?? [];
  if (!items.length) return null;
  return (
    <section aria-labelledby="dep-h" className="space-y-2">
      <h3 id="dep-h" className="font-semibold">{tt('title')}</h3>
      <p className="text-sm text-gray-600">{tt('explain')}</p>
      <ul className="space-y-2">{items.map((d) => <CustomerDeposit key={d.id} d={d} refresh={() => qc.invalidateQueries({ queryKey: key })} />)}</ul>
    </section>
  );
}

/** The shop's side: ask for a deposit, cancel the request, or give money back. */
function ShopDeposit({ businessId, d, refresh }: { businessId: string; d: Deposit; refresh: () => Promise<unknown> }) {
  const tt = useTranslations('deposits');
  const auth = useAuthManager();
  const keys = useKeys();
  const [amount, setAmount] = useState('');
  const path = { business_id: businessId, deposit_id: d.id };
  const act = useMutation({
    mutationFn: async (action: 'cancel' | 'refund') => {
      if (action === 'cancel') return void unwrap(await auth.client.POST('/v1/businesses/{business_id}/deposits/{deposit_id}/cancel', { params: { path } }));
      const what = `refund:${d.id}:${amount}`;
      unwrap(await auth.client.POST('/v1/businesses/{business_id}/deposits/{deposit_id}/refund', { params: { path, header: { 'Idempotency-Key': keys.key(what) } }, body: { amount: amount ? Number(amount) : null } }));
      keys.done(what);
    },
    onSuccess: async () => { setAmount(''); await refresh(); },
  });
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3">
      <DepositSummary d={d} />
      <Problem error={act.error} />
      {d.can_cancel ? <Button variant="ghost" loading={act.isPending} onClick={() => act.mutate('cancel')}>{tt('cancel')}</Button> : null}
      {d.can_refund ? (
        <div className="space-y-2">
          <label className="block text-sm font-medium">{tt('refundAmount')}
            <input inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ''))} className={INPUT} />
          </label>
          <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate('refund')}>{tt('refund')}</Button>
        </div>
      ) : null}
    </li>
  );
}

function AskForm({ businessId, ticketId, limits, bps, blocked, refresh }: { businessId: string; ticketId: string; limits: Record<Milestone, number>; bps: number; blocked: boolean; refresh: () => Promise<unknown> }) {
  const tt = useTranslations('deposits');
  const tc = useTranslations('commission');
  const auth = useAuthManager();
  const keys = useKeys();
  const open = (['parts', 'completion'] as const).filter((m) => limits[m] > 0);
  const [chosen, setChosen] = useState<Milestone>('parts');
  const milestone = open.includes(chosen) ? chosen : open[0]!;
  const [amount, setAmount] = useState('');
  const [note, setNote] = useState('');
  const ask = useMutation({
    mutationFn: async () => {
      const what = `ask:${ticketId}:${milestone}:${amount}`;
      unwrap(await auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/deposits', { params: { path: { business_id: businessId, ticket_id: ticketId }, header: { 'Idempotency-Key': keys.key(what) } }, body: { milestone, amount: Number(amount), note: note.trim() || null } }));
      keys.done(what);
    },
    onSuccess: async () => { setAmount(''); setNote(''); await refresh(); },
  });
  return (
    <fieldset className="space-y-2 rounded-lg bg-gray-50 p-3">
      <legend className="font-semibold">{tt('request')}</legend>
      {open.map((m) => (
        <label key={m} className="flex min-h-12 items-center gap-2 text-sm">
          <input type="radio" name="milestone" checked={m === milestone} onChange={() => setChosen(m)} />
          {tt(`milestone.${m}`)} · {tt('upTo', { amount: money(limits[m], 'RWF') })}
        </label>
      ))}
      <label className="block text-sm font-medium">{tt('amount')}
        <input inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ''))} className={INPUT} />
      </label>
      <label className="block text-sm font-medium">{tt('note')}
        <input value={note} maxLength={140} onChange={(e) => setNote(e.target.value)} className={INPUT} />
      </label>
      {bps && Number(amount) > 0 ? <p className="text-sm">{tc('willTake', { rate: rate(bps), amount: money(cut(Number(amount), bps), 'RWF') })}</p> : null}
      <Problem error={ask.error} />
      <Button loading={ask.isPending} disabled={blocked || Number(amount) < 500 || Number(amount) > limits[milestone]} onClick={() => ask.mutate()}>{tt('send')}</Button>
    </fieldset>
  );
}

export function ShopTicketDeposits({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const tt = useTranslations('deposits');
  const auth = useAuthManager();
  const qc = useQueryClient();
  const key = ['deposits', 'shop', ticketId];
  const query = useQuery({
    queryKey: key,
    retry: false, // technicians and cashiers may not see money
    refetchInterval: 20_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/tickets/{ticket_id}/deposits', { params: { path: { business_id: businessId, ticket_id: ticketId } } })),
  });
  const v = query.data;
  if (!v?.items) return null;
  const canAsk = v.max_parts > 0 || v.max_completion > 0;
  if (!v.items.length && !canAsk) return null;
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  return (
    <section aria-labelledby="sdep-h" className="space-y-2">
      <h2 id="sdep-h" className="font-semibold">{tt('title')}</h2>
      <ul className="space-y-2">{v.items.map((d) => <ShopDeposit key={d.id} businessId={businessId} d={d} refresh={refresh} />)}</ul>
      {canAsk ? <AskForm businessId={businessId} ticketId={ticketId} limits={{ parts: v.max_parts, completion: v.max_completion }} bps={v.commission_bps ?? 0} blocked={!!v.commission_terms_required} refresh={refresh} /> : null}
    </section>
  );
}

export function DepositStatement({ businessId }: { businessId: string }) {
  const tt = useTranslations('deposits');
  const tc = useTranslations('commission');
  const auth = useAuthManager();
  const query = useQuery({
    queryKey: ['deposits', 'statement', businessId],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/deposits', { params: { path: { business_id: businessId } } })),
  });
  const v = query.data;
  if (!v?.items) return null;
  return (
    <section aria-labelledby="stm-h" className="space-y-2">
      <h2 id="stm-h" className="font-semibold">{tt('statement')}</h2>
      <dl className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        {([['held', v.held_total], ['releasedTotal', v.released_total], ['refundedTotal', v.refunded_total], ['takenTotal', v.commission_total]] as const).map(([label, total]) => (
          <div key={label}><dt className="text-gray-600">{label === 'takenTotal' ? tc(label) : tt(label)}</dt><dd className="font-semibold">{money(total, 'RWF')}</dd></div>
        ))}
      </dl>
      {v.items.length === 0 ? <p className="text-sm text-gray-600">{tt('none')}</p> : null}
      <ul className="space-y-2">{v.items.map((d) => <li key={d.id} className="rounded-lg border border-gray-200 p-3"><DepositSummary d={d} /></li>)}</ul>
    </section>
  );
}
