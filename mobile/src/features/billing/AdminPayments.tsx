import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { AdminMoney } from './AdminMoney';
import { OnlinePayments } from './AdminOnline';
import { Button, Card, ErrorBanner, Heading, Loading, Muted, TextField, useTheme } from '@/ui';

/** Platform roles that hold `billing.manage`. Only hides controls: the API is the authority. */
export const canManageBilling = (roles: readonly string[] | undefined): boolean => !!roles?.includes('admin');

type Row = components['schemas']['AdminInvoiceOut'];

function Payment({ row }: { row: Row }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  // Left empty on purpose: type what the MoMo statement shows.
  const [amount, setAmount] = useState('');
  const path = { invoice_id: row.id };
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-billing'] }) });
  return (
    <Card testID={`payment-${row.id}`}>
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{`${row.business_name} · ${row.reference} · ${money(row.amount)}`}</Text>
        <Muted>{tt('billing.admin.check', { txn: row.momo_txn_id ?? '' })}</Muted>
        <TextField label={t('billing.admin.received')} value={amount} onChangeText={(v) => setAmount(v.replace(/\D/g, ''))} keyboardType="number-pad" />
        {act.error ? <ErrorBanner error={act.error} /> : null}
        <Button title={t('billing.admin.confirm')} testID={`confirm-${row.id}`} disabled={!amount} loading={act.isPending} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/billing/invoices/{invoice_id}/confirm', { params: { path }, body: { amount_received: Number(amount) } })))} />
        {(['not_found', 'amount_mismatch', 'duplicate', 'other'] as const).map((reason) => (
          <Button key={reason} variant="ghost" title={`${t('billing.admin.reject')}: ${tt(`billing.reason.${reason}`)}`} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/billing/invoices/{invoice_id}/reject', { params: { path }, body: { reason } })))} />
        ))}
      </View>
    </Card>
  );
}

export function AdminPaymentsScreen() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const queue = useQuery({ queryKey: ['admin-billing'], queryFn: () => call(auth.client.GET('/v1/admin/billing/invoices', { params: { query: { status: 'submitted' } } })) });
  const rows = Array.isArray(queue.data) ? queue.data : [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('billing.admin.queue')}</Heading>
      {queue.isPending ? <Loading /> : null}
      {queue.error ? <ErrorBanner error={queue.error} /> : null}
      {queue.isSuccess && rows.length === 0 ? <Muted>{t('billing.admin.empty')}</Muted> : null}
      {rows.map((row) => <Payment key={row.id} row={row} />)}
      <OnlinePayments />
      <AdminMoney />
    </ScrollView>
  );
}
