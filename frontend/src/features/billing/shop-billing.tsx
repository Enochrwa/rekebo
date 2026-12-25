'use client';

import { DepositStatement } from '@/features/deposits/deposits';
import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useShop } from '@/features/dashboard/shop-shell';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';
import { OnlinePay, inFlight } from './online-pay';
import { PlanCard } from './plan-card';

type Billing = components['schemas']['BillingOut'];
type Months = 1 | 3 | 12;

const day = (iso: string) => new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(iso));
export const idemKey = () => crypto.randomUUID();

export function ShopBilling({ businessId }: { businessId: string }) {
  const tt = useTranslations('billing');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const owner = useShop(businessId).data?.my_role === 'owner';
  const path = { business_id: businessId };
  const key = ['biz', businessId, 'billing'];
  const [months, setMonths] = useState<Months>(1);
  const [txn, setTxn] = useState('');
  // One key per intent: a retry after a dropped connection must not create a second invoice.
  const intent = useRef<{ for: string; key: string }>({ for: '', key: '' });
  const keyFor = (what: string) => {
    if (intent.current.for !== what) intent.current = { for: what, key: idemKey() };
    return intent.current.key;
  };

  const view = useQuery({ queryKey: key, queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/subscription', { params: { path } })) });
  const plans = useQuery({ queryKey: ['plans'], queryFn: async () => unwrap(await auth.client.GET('/v1/plans')) });
  const act = useMutation({
    mutationFn: async (run: () => Promise<Billing>) => run(),
    onSuccess: (data) => {
      qc.setQueryData(key, data);
      setTxn('');
      intent.current = { for: '', key: '' };
    },
  });
  const invoice = (plan_code: string) => act.mutate(async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/invoices', { params: { path, header: { 'Idempotency-Key': keyFor(`i:${plan_code}:${months}`) } }, body: { plan_code, months } })));
  const pay = (invoice_id: string) => act.mutate(async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/invoices/{invoice_id}/payment', { params: { path: { ...path, invoice_id }, header: { 'Idempotency-Key': keyFor(`p:${invoice_id}:${txn}`) } }, body: { momo_txn_id: txn } })));
  const cancelInvoice = (invoice_id: string) => act.mutate(async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/invoices/{invoice_id}/cancel', { params: { path: { ...path, invoice_id } } })));
  const renewal = (cancel: boolean) => act.mutate(async () => unwrap(await auth.client.PUT('/v1/businesses/{business_id}/subscription/cancellation', { params: { path }, body: { cancel } })));

  const error = view.error ?? act.error;
  const b = view.data;
  const open = b?.open_invoice;
  const sub = b?.subscription;
  // The newest attempt on the open invoice decides what the owner sees.
  const attempt = open ? b?.payments?.find((p) => p.invoice_id === open.id) : undefined;
  const asking = inFlight(attempt);
  // Money we hold but have not applied: say so, and do not invite a second payment.
  const held = attempt?.status === 'review' && !attempt.resolution;
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{tt('title')}</h1>
      {error ? <Alert kind="error">{tr(problemRef(error).key as never)}</Alert> : null}
      {b ? (
        <>
          <p className="font-semibold">{tt('current', { plan: tt(`plan.${b.plan_code}` as never) })}</p>
          {b.pilot_ends_at ? <Alert>{tt('pilotEnds', { date: day(b.pilot_ends_at) })}</Alert> : null}
          {sub?.status === 'active' ? <p className="text-sm">{sub.cancel_at_period_end ? tt('willEnd', { date: day(sub.period_end) }) : tt('until', { date: day(sub.period_end) })}</p> : null}
          {sub?.status === 'past_due' ? <Alert kind="error">{tt('pastDue')}</Alert> : null}
          {sub?.status === 'ended' ? <Alert>{tt('ended')}</Alert> : null}

          <section className="space-y-1 rounded-lg bg-gray-50 p-3" aria-labelledby="proof-h">
            <h2 id="proof-h" className="font-semibold">{tt('proofTitle')}</h2>
            <p className="text-sm">{b.proof.unlocked ? tt('proofDone', { count: b.proof.enquiries }) : tt('proofWaiting', { count: b.proof.enquiries, needed: b.proof.needed })}</p>
            {b.proof.unlocked ? null : <progress className="w-full" max={b.proof.needed} value={b.proof.enquiries} aria-label={tt('proofTitle')} />}
            <p className="text-sm text-gray-600">{tt('proofPromise', { target: b.proof.monthly_target })}</p>
          </section>

          {open ? (
            <section className="space-y-3 rounded-lg border border-teal-600 p-4" aria-labelledby="open-h">
              <h2 id="open-h" className="font-semibold">{tt('invoice', { ref: open.reference })} · {money(open.amount, open.currency)}</h2>
              {open.reject_reason ? <Alert kind="error">{tt(`reason.${open.reject_reason}` as never)}</Alert> : null}
              {held ? <Alert>{tt('online.review')}</Alert> : null}
              {open.status === 'open' && owner && b.online_payment && !held ? <OnlinePay key={open.id} businessId={businessId} invoice={open} attempt={attempt} /> : null}
              {open.status === 'submitted' ? <Alert>{tt('waiting')}</Alert> : asking || held ? null : (
                <>
                  {b.online_payment ? <h3 className="font-semibold">{tt('online.byHand')}</h3> : null}
                  <p className="text-sm">{b.pay_to.momo_pay_code ? tt('payHow', { amount: money(open.amount, open.currency), code: b.pay_to.momo_pay_code, name: b.pay_to.account_name, ref: open.reference }) : tt('payContact')}</p>
                  {owner ? (
                    <>
                      <label className="block text-sm font-medium">{tt('txnLabel')}
                        <input value={txn} onChange={(e) => setTxn(e.target.value)} maxLength={60} autoComplete="off" className="mt-1 min-h-12 w-full rounded-lg border border-gray-300 px-3" />
                      </label>
                      <Button disabled={txn.trim().length < 6} loading={act.isPending} onClick={() => pay(open.id)}>{tt('sendTxn')}</Button>
                      <Button variant="ghost" onClick={() => cancelInvoice(open.id)}>{tt('cancelInvoice')}</Button>
                    </>
                  ) : <p className="text-sm">{tt('ownerOnly')}</p>}
                </>
              )}
            </section>
          ) : owner && b.proof.unlocked ? (
            <section className="space-y-3">
              <div role="radiogroup" className="flex gap-2">
                {([1, 3, 12] as const).map((n) => <Button key={n} role="radio" aria-checked={months === n} variant={months === n ? 'primary' : 'secondary'} onClick={() => setMonths(n)}>{tt(`months${n}`)}</Button>)}
              </div>
              {(plans.data ?? []).filter((p) => p.price > 0).map((p) => (
                <PlanCard key={p.code} plan={p}><Button loading={act.isPending} onClick={() => invoice(p.code)}>{tt('choose')}</Button></PlanCard>
              ))}
            </section>
          ) : null}

          {owner && sub && sub.status !== 'ended' ? <Button variant="secondary" onClick={() => renewal(!sub.cancel_at_period_end)}>{sub.cancel_at_period_end ? tt('resumeRenewal') : tt('stopRenewal')}</Button> : null}

          {b.guarantee_months.length ? (
            <section className="space-y-1">
              <h2 className="font-semibold">{tt('months')}</h2>
              <ul className="text-sm">{b.guarantee_months.map((w) => <li key={w.starts_at}>{day(w.starts_at)} – {day(w.ends_at)}: {tt(`window.${w.status}`)}</li>)}</ul>
            </section>
          ) : null}

          <section className="space-y-1">
            <h2 className="font-semibold">{tt('history')}</h2>
            {b.invoices.length === 0 ? <p className="text-sm text-gray-600">{tt('none')}</p> : (
              <ul className="divide-y text-sm">{b.invoices.map((i) => <li key={i.id} className="flex justify-between gap-2 py-2"><span>{i.reference} · {day(i.created_at)}</span><span>{money(i.amount, i.currency)} · {tt(`status.${i.status}`)}{i.status === 'paid' ? <> · <Link className="underline" href={`/shop/${businessId}/billing/receipt/${i.id}`}>{tt('online.receipt')}</Link></> : null}</span></li>)}</ul>
            )}
          </section>
        </>
      ) : null}
      <DepositStatement businessId={businessId} />
    </main>
  );
}
