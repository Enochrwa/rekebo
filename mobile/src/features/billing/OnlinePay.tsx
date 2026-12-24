import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, ErrorBanner, Muted, TextField } from '@/ui';

type Payment = components['schemas']['PaymentOut'];
type Invoice = components['schemas']['InvoiceOut'];

export const inFlight = (p: Payment | undefined) => p?.status === 'created' || p?.status === 'pending';
const POLL_MS = 4000;

/** Pay one invoice by approving a prompt on a phone. Rendered only where the app may take payment. */
export function OnlinePay({ businessId, invoice, attempt, newKey }: { businessId: string; invoice: Invoice; attempt: Payment | undefined; newKey: () => string }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const billingKey = ['biz', businessId, 'billing'];
  const [phone, setPhone] = useState('');
  // Kept across a dropped connection, so a retry never sends a second prompt.
  const intent = useRef({ for: '', key: '' });

  const start = useMutation({
    mutationFn: () => {
      const what = `${invoice.id}:${phone.trim()}`;
      if (intent.current.for !== what) intent.current = { for: what, key: newKey() };
      return call(auth.client.POST('/v1/businesses/{business_id}/invoices/{invoice_id}/payments', { params: { path: { business_id: businessId, invoice_id: invoice.id }, header: { 'Idempotency-Key': intent.current.key } }, body: { phone: phone.trim() || null } }));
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
      const now = await call(auth.client.POST('/v1/businesses/{business_id}/payments/{payment_id}/check', { params: { path: { business_id: businessId, payment_id: attempt!.id } } }));
      if (!inFlight(now)) await qc.invalidateQueries({ queryKey: billingKey });
      return now;
    },
  });

  if (asking) {
    return (
      <View style={{ gap: 8 }} testID="payment-waiting">
        <Banner>{tt('billing.online.waiting', { last4: attempt!.phone_last4 })}</Banner>
        {check.error ? <ErrorBanner error={check.error} /> : null}
        <Button variant="secondary" title={t('billing.online.checkNow')} loading={check.isFetching} onPress={() => void check.refetch()} />
      </View>
    );
  }
  return (
    <View style={{ gap: 8 }}>
      {attempt?.status === 'failed' || attempt?.status === 'expired' ? <Banner kind="error">{tt(`billing.online.failed.${attempt.failure_code ?? 'other'}`)}</Banner> : null}
      {start.error ? <ErrorBanner error={start.error} /> : null}
      <Muted>{t('billing.online.intro')}</Muted>
      <TextField label={t('billing.online.phone')} value={phone} onChangeText={setPhone} keyboardType="phone-pad" autoComplete="tel" maxLength={32} />
      <Button testID="send-prompt" title={tt('billing.online.send', { amount: money(invoice.amount) })} loading={start.isPending} onPress={() => start.mutate()} />
    </View>
  );
}
