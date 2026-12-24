'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';

type Payment = components['schemas']['PaymentOut'];
type Invoice = components['schemas']['InvoiceOut'];

export const inFlight = (p: Payment | undefined) => p?.status === 'created' || p?.status === 'pending';
const POLL_MS = 4000;

/** Pay one invoice by approving a prompt on a phone. Rekebo never sees a PIN. */
export function OnlinePay({ businessId, invoice, attempt }: { businessId: string; invoice: Invoice; attempt: Payment | undefined }) {
  const tt = useTranslations('billing.online');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const billingKey = ['biz', businessId, 'billing'];
  const [phone, setPhone] = useState('');
  // Kept across a dropped connection, so a retry never sends a second prompt.
  const intent = useRef<{ for: string; key: string }>({ for: '', key: '' });

  const start = useMutation({
    mutationFn: async () => {
      const what = `${invoice.id}:${phone.trim()}`;
      if (intent.current.for !== what) intent.current = { for: what, key: crypto.randomUUID() };
      return unwrap(
        await auth.client.POST('/v1/businesses/{business_id}/invoices/{invoice_id}/payments', {
          params: { path: { business_id: businessId, invoice_id: invoice.id }, header: { 'Idempotency-Key': intent.current.key } },
          body: { phone: phone.trim() || null },
        }),
      );
    },
    onSuccess: async () => {
      intent.current = { for: '', key: '' };
      await qc.invalidateQueries({ queryKey: billingKey });
    },
  });

  const asking = inFlight(attempt);
  const check = useQuery({
    queryKey: ['biz', businessId, 'payment', attempt?.id],
    enabled: asking,
    refetchInterval: POLL_MS,
    queryFn: async () => {
      const now = unwrap(await auth.client.POST('/v1/businesses/{business_id}/payments/{payment_id}/check', { params: { path: { business_id: businessId, payment_id: attempt!.id } } }));
      if (!inFlight(now)) await qc.invalidateQueries({ queryKey: billingKey });
      return now;
    },
  });

  if (asking) {
    return (
      <div className="space-y-2" role="status">
        <Alert>{tt('waiting', { last4: attempt!.phone_last4 })}</Alert>
        {check.error ? <Alert kind="error">{tr(problemRef(check.error).key as never)}</Alert> : null}
        <Button variant="secondary" loading={check.isFetching} onClick={() => check.refetch()}>{tt('checkNow')}</Button>
      </div>
    );
  }
  return (
    <div className="space-y-2">
      <h3 className="font-semibold">{tt('title')}</h3>
      {attempt?.status === 'failed' || attempt?.status === 'expired' ? <Alert kind="error">{tt(`failed.${attempt.failure_code ?? 'other'}` as never)}</Alert> : null}
      {start.error ? <Alert kind="error">{tr(problemRef(start.error).key as never)}</Alert> : null}
      <p className="text-sm text-gray-600">{tt('intro')}</p>
      <label className="block text-sm font-medium">{tt('phone')}
        <input type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} maxLength={32} className="mt-1 min-h-12 w-full rounded-lg border border-gray-300 px-3" />
      </label>
      <Button loading={start.isPending} onClick={() => start.mutate()}>{tt('send', { amount: money(invoice.amount, invoice.currency) })}</Button>
    </div>
  );
}
