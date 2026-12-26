import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, ErrorBanner, Muted, TextField, useTheme } from '@/ui';

type Row = components['schemas']['AdminPaymentOut'];

function Item({ row }: { row: Row }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [ref, setRef] = useState('');
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-billing'] }) });
  const path = { payment_id: row.id };
  const resolve = (action: 'apply' | 'refunded') =>
    act.mutate(() => call(auth.client.POST('/v1/admin/billing/payments/{payment_id}/resolve', { params: { path }, body: { action, refund_ref: action === 'refunded' ? ref.trim() : null } })));
  return (
    <Card testID={`online-${row.id}`}>
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{`${row.business_name} · ${row.reference} · ${money(row.amount)}`}</Text>
        {row.provider_ref ? <Muted>{tt('billing.admin.online.providerRef', { ref: row.provider_ref })}</Muted> : null}
        {act.error ? <ErrorBanner error={act.error} /> : null}
        {row.status === 'review' ? (
          <>
            <Muted>{tt(`billing.admin.online.reason.${row.review_reason}`)}</Muted>
            {row.received !== null ? <Muted>{tt('billing.admin.online.received', { amount: money(row.received), invoice: row.invoice_reference })}</Muted> : null}
            <Button variant="secondary" title={t('billing.admin.online.apply')} loading={act.isPending} onPress={() => resolve('apply')} />
            <Button variant="secondary" title={tt('deposits.admin.refundViaProvider')} loading={act.isPending} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/billing/payments/{payment_id}/refund', { params: { path } })))} />
            <TextField label={t('billing.admin.online.refundRef')} value={ref} onChangeText={setRef} maxLength={40} autoCapitalize="characters" autoCorrect={false} />
            <Button variant="danger" testID={`refunded-${row.id}`} title={t('billing.admin.online.refunded')} disabled={ref.trim().length < 4} loading={act.isPending} onPress={() => resolve('refunded')} />
          </>
        ) : (
          <Button variant="secondary" title={t('billing.admin.online.check')} loading={act.isPending} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/billing/payments/{payment_id}/check', { params: { path } })))} />
        )}
      </View>
    </Card>
  );
}

function Queue({ status, title, empty }: { status: 'review' | 'pending'; title: string; empty: string }) {
  const th = useTheme();
  const auth = useAuthManager();
  const query = useQuery({ queryKey: ['admin-billing', 'online', status], queryFn: () => call(auth.client.GET('/v1/admin/billing/payments', { params: { query: { status } } })) });
  const rows = Array.isArray(query.data) ? query.data.filter((r) => !r.resolution) : [];
  return (
    <View style={{ gap: 12 }}>
      <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{title}</Text>
      {query.error ? <ErrorBanner error={query.error} /> : null}
      {query.isSuccess && rows.length === 0 ? <Muted>{empty}</Muted> : null}
      {rows.map((row) => <Item key={row.id} row={row} />)}
    </View>
  );
}

export function OnlinePayments() {
  const { t } = useI18n();
  return (
    <>
      <Queue status="review" title={t('billing.admin.online.review')} empty={t('billing.admin.online.reviewEmpty')} />
      <Queue status="pending" title={t('billing.admin.online.pending')} empty={t('billing.admin.online.pendingEmpty')} />
    </>
  );
}
