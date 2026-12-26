'use client';

import { AdminMoney } from './admin-money';
import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';
import { OnlinePayments } from './admin-online';

type Invoice = components['schemas']['AdminInvoiceOut'];
type Settings = components['schemas']['SettingsBody'];
type Plan = components['schemas']['PlanOut'];

const input = 'mt-1 min-h-12 w-full rounded-lg border border-gray-300 px-3';
const NUMBERS = ['unlock_enquiries', 'monthly_guarantee', 'invoice_due_days', 'grace_days'] as const;
const TEXTS = ['momo_pay_code', 'momo_account_name'] as const;

function useAct() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'billing'] }) });
}

function Problem({ error }: { error: unknown }) {
  const tr = useTranslations();
  return error ? <Alert kind="error">{tr(problemRef(error).key as never)}</Alert> : null;
}

function Payment({ row }: { row: Invoice }) {
  const tt = useTranslations('billing');
  const auth = useAuthManager();
  const act = useAct();
  // Deliberately empty: the admin types what the statement shows, not what the invoice says.
  const [amount, setAmount] = useState('');
  const path = { invoice_id: row.id };
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3">
      <p className="font-semibold">{row.business_name} · {row.reference} · {money(row.amount, row.currency)}</p>
      <p className="text-sm">{tt('admin.check', { txn: row.momo_txn_id ?? '' })}</p>
      <label className="block text-sm font-medium">{tt('admin.received')}<input inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ''))} className={input} /></label>
      <Problem error={act.error} />
      <Button disabled={!amount} loading={act.isPending} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/invoices/{invoice_id}/confirm', { params: { path }, body: { amount_received: Number(amount) } })))}>{tt('admin.confirm')}</Button>
      <div className="flex flex-wrap gap-2">
        {(['not_found', 'amount_mismatch', 'duplicate', 'other'] as const).map((reason) => (
          <Button key={reason} variant="ghost" onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/invoices/{invoice_id}/reject', { params: { path }, body: { reason } })))}>{tt('admin.reject')}: {tt(`reason.${reason}`)}</Button>
        ))}
      </div>
    </li>
  );
}

function SettingsForm({ initial }: { initial: Settings }) {
  const tt = useTranslations('billing.admin');
  const auth = useAuthManager();
  const act = useAct();
  const [f, setF] = useState(initial);
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">{tt('settings')}</h2>
      {NUMBERS.map((k) => <label key={k} className="block text-sm font-medium">{tt(k)}<input type="number" min={0} value={f[k]} onChange={(e) => setF({ ...f, [k]: Number(e.target.value) })} className={input} /></label>)}
      {TEXTS.map((k) => <label key={k} className="block text-sm font-medium">{tt(k)}<input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} className={input} /></label>)}
      <Problem error={act.error} />
      {act.isSuccess ? <Alert kind="success">{tt('saved')}</Alert> : null}
      <Button loading={act.isPending} onClick={() => act.mutate(async () => unwrap(await auth.client.PUT('/v1/admin/billing/settings', { body: f })))}>{tt('save')}</Button>
    </section>
  );
}

function Offer({ plan }: { plan: Plan }) {
  const tt = useTranslations('billing');
  const auth = useAuthManager();
  const act = useAct();
  const [price, setPrice] = useState(plan.price);
  const [on, setOn] = useState(plan.on_sale);
  return (
    <section className="space-y-2 rounded-lg border border-gray-200 p-3">
      <h2 className="font-semibold">{tt(`plan.${plan.code}` as never)}</h2>
      <label className="block text-sm font-medium">{tt('admin.price')}<input type="number" min={0} value={price} onChange={(e) => setPrice(Number(e.target.value))} className={input} /></label>
      <label className="flex min-h-12 items-center gap-2 text-sm"><input type="checkbox" checked={on} onChange={(e) => setOn(e.target.checked)} />{tt('admin.onSale')}</label>
      <Problem error={act.error} />
      <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate(async () => unwrap(await auth.client.PUT('/v1/admin/billing/plans/{code}', { params: { path: { code: plan.code } }, body: { price, is_active: on } })))}>{tt('admin.save')}</Button>
    </section>
  );
}

function EndPilot() {
  const tt = useTranslations('billing.admin');
  const auth = useAuthManager();
  const act = useAct();
  const [id, setId] = useState('');
  const [days, setDays] = useState(30);
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">{tt('endPilot')}</h2>
      <label className="block text-sm font-medium">{tt('shopId')}<input value={id} onChange={(e) => setId(e.target.value.trim())} className={input} /></label>
      <label className="block text-sm font-medium">{tt('noticeDays')}<input type="number" min={14} value={days} onChange={(e) => setDays(Number(e.target.value))} className={input} /></label>
      <Problem error={act.error} />
      {act.isSuccess ? <Alert kind="success">{tt('saved')}</Alert> : null}
      <Button variant="danger" disabled={!id || days < 14} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/shops/{business_id}/end-pilot', { params: { path: { business_id: id } }, body: { notice_days: days } })))}>{tt('giveNotice')}</Button>
    </section>
  );
}

export function AdminBilling() {
  const tt = useTranslations('billing');
  const auth = useAuthManager();
  const queue = useQuery({ queryKey: ['admin', 'billing', 'queue'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/invoices', { params: { query: { status: 'submitted' } } })) });
  const settings = useQuery({ queryKey: ['admin', 'billing', 'settings'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/settings')) });
  const plans = useQuery({ queryKey: ['admin', 'billing', 'plans'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/plans')) });
  const books = useQuery({ queryKey: ['admin', 'billing', 'ledger'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/ledger')) });
  return (
    <div className="max-w-md space-y-6">
      <Problem error={queue.error ?? settings.error} />
      <section className="space-y-2">
        <h2 className="font-semibold">{tt('admin.queue')}</h2>
        {queue.data?.length === 0 ? <p className="text-sm text-gray-600">{tt('admin.empty')}</p> : null}
        <ul className="space-y-2">{queue.data?.map((row) => <Payment key={row.id} row={row} />)}</ul>
      </section>
      <OnlinePayments />
      <AdminMoney />
      {plans.data?.filter((p) => p.code !== 'free' && p.code !== 'pilot').map((p) => <Offer key={p.code} plan={p} />)}
      {settings.data ? <SettingsForm initial={settings.data} /> : null}
      <EndPilot />
      <section className="space-y-1">
        <h2 className="font-semibold">{tt('admin.ledger')}</h2>
        <ul className="text-sm">{books.data?.map((b) => <li key={b.account + b.currency}>{b.account}: {money(b.balance, b.currency)}</li>)}</ul>
      </section>
    </div>
  );
}
