import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, ErrorBanner, Muted, TextField, useTheme } from '@/ui';

type Row = components['schemas']['MoneyExceptionOut'];

function Item({ row }: { row: Row }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [refund, setRefund] = useState('');
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-money'] }) });
  return (
    <Card testID={`money-${row.deposit_reference}`}>
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{`${row.business_name} · ${row.deposit_reference} · ${money(row.amount)}`}</Text>
        <Muted>{tt(`deposits.admin.${row.kind}`)}</Muted>
        {act.error ? <ErrorBanner error={act.error} /> : null}
        {row.transfer_id ? (
          <Button variant="secondary" title={tt('deposits.admin.retry')} loading={act.isPending} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/billing/transfers/{transfer_id}/retry', { params: { path: { transfer_id: row.transfer_id! } } })))} />
        ) : (
          <>
            {/* The case itself is read on the web; the share-out can be done here. */}
            <Muted>{tt('deposits.admin.settleHelp')}</Muted>
            <TextField label={tt('deposits.admin.refundToCustomer')} value={refund} onChangeText={(v) => setRefund(v.replace(/\D/g, ''))} keyboardType="number-pad" />
            <Button testID={`settle-${row.deposit_reference}`} title={tt('deposits.admin.settle')} disabled={refund === '' || Number(refund) > row.amount} loading={act.isPending} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/disputes/{dispute_id}/settlement', { params: { path: { dispute_id: row.dispute_id! } }, body: { refund_amount: Number(refund) } })))} />
          </>
        )}
      </View>
    </Card>
  );
}

/** Failed payouts, decided cases still holding money, and whether the books agree. Reconciliation
 * files are compared on the web, where a CSV can be pasted. */
export function AdminMoney() {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const rows = useQuery({ queryKey: ['admin-money', 'exceptions'], queryFn: () => call(auth.client.GET('/v1/admin/billing/deposits/exceptions')) });
  const books = useQuery({ queryKey: ['admin-money', 'books'], queryFn: () => call(auth.client.GET('/v1/admin/billing/books')) });
  const items = Array.isArray(rows.data) ? rows.data : [];
  // Several deposits of one case are settled together: show the case once, with their sum.
  const merged = items.reduce<Row[]>((out, r) => {
    const same = r.dispute_id ? out.find((o) => o.dispute_id === r.dispute_id) : undefined;
    if (same) same.amount += r.amount;
    else out.push({ ...r });
    return out;
  }, []);
  const wrong = Array.isArray(books.data) ? books.data.filter((b) => !b.ok) : [];
  return (
    <View style={{ gap: 12 }}>
      <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{tt('deposits.admin.title')}</Text>
      {rows.error ? <ErrorBanner error={rows.error} /> : null}
      {rows.isSuccess && merged.length === 0 ? <Muted>{tt('deposits.admin.empty')}</Muted> : null}
      {merged.map((r) => <Item key={r.transfer_id ?? r.dispute_id ?? r.deposit_reference} row={r} />)}
      {books.isSuccess && wrong.length === 0 ? <Muted>{tt('deposits.books.ok')}</Muted> : null}
      {wrong.map((b) => <Banner key={b.check} kind="error">{tt('deposits.books.mismatch', { check: b.check, expected: b.expected, actual: b.actual })}</Banner>)}
    </View>
  );
}
