'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useShop } from '@/features/dashboard/shop-shell';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';

/** A printable record of one paid invoice. It is not a tax invoice. */
export function Receipt({ businessId, invoiceId }: { businessId: string; invoiceId: string }) {
  const tt = useTranslations('billing');
  const tr = useTranslations();
  const auth = useAuthManager();
  const shop = useShop(businessId).data;
  const view = useQuery({
    queryKey: ['biz', businessId, 'billing'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/subscription', { params: { path: { business_id: businessId } } })),
  });
  const invoice = view.data?.invoices.find((i) => i.id === invoiceId && i.status === 'paid');
  const rows: [string, string][] = invoice
    ? [
        [tt('receipt.shop'), shop?.name ?? ''],
        [tt('receipt.invoice'), invoice.reference],
        [tt('receipt.plan'), tt(`plan.${invoice.plan_code}` as never)],
        [tt('receipt.months'), String(invoice.months)],
        [tt('receipt.amount'), money(invoice.amount, invoice.currency)],
        [tt('receipt.paidOn'), invoice.paid_at ? new Intl.DateTimeFormat(undefined, { dateStyle: 'long' }).format(new Date(invoice.paid_at)) : ''],
        [tt('receipt.method'), tt(invoice.paid_via === 'online' ? 'receipt.online' : 'receipt.manual')],
      ]
    : [];
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{tt('receipt.title')}</h1>
      {view.error ? <Alert kind="error">{tr(problemRef(view.error).key as never)}</Alert> : null}
      {view.data && !invoice ? <Alert>{tt('receipt.missing')}</Alert> : null}
      {invoice ? (
        <>
          <dl className="divide-y rounded-lg border border-gray-200 px-3">
            {rows.map(([k, v]) => <div key={k} className="flex justify-between gap-4 py-2"><dt className="text-sm text-gray-600">{k}</dt><dd className="text-right font-medium">{v}</dd></div>)}
          </dl>
          <Button className="print:hidden" onClick={() => window.print()}>{tt('receipt.print')}</Button>
        </>
      ) : null}
    </main>
  );
}
