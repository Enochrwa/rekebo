import type { components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Linking, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, Chip, ErrorBanner, Heading, Muted, useTheme } from '@/ui';

type Row = components['schemas']['AdminSupplierOut'];
const TABS = ['pending', 'approved', 'suspended', 'rejected'] as const;
const REASONS = ['incomplete', 'not_a_parts_seller', 'unreachable', 'policy', 'other'] as const;

/** UI mirror of `suppliers.manage`: the API is the authority. */
export const canManageSuppliers = (roles: readonly string[] | null | undefined) => !!roles?.some((r) => r === 'admin' || r === 'moderator');

export function AdminSuppliersScreen() {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const [tab, setTab] = useState<(typeof TABS)[number]>('pending');
  const list = useInfiniteQuery({
    queryKey: ['admin', 'suppliers', tab],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/admin/suppliers', { params: { query: { status: tab, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Heading>{t('admin.nav.suppliers')}</Heading>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {TABS.map((s) => <Chip key={s} label={tt(`parts.tab.${s}`)} selected={tab === s} onPress={() => setTab(s)} testID={`tab-${s}`} />)}
      </View>
      {list.error ? <ErrorBanner error={list.error} /> : null}
      {list.isSuccess && items.length === 0 ? <Muted>{t('parts.queueEmpty')}</Muted> : null}
      {items.map((row) => <SupplierCard key={row.id} row={row} />)}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

function SupplierCard({ row }: { row: Row }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [reason, setReason] = useState<(typeof REASONS)[number] | null>(null);
  const decide = useMutation({
    mutationFn: (action: 'approve' | 'reject' | 'suspend') => call(auth.client.POST('/v1/admin/suppliers/{supplier_id}/decision', { params: { path: { supplier_id: row.id } }, body: { action, reason: action === 'approve' ? null : reason } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'suppliers'] }),
  });
  return (
    <Card testID={`supplier-${row.id}`}>
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{`${row.business_name} · ${tt(`duka.tier.${row.verification_tier}`)}`}</Text>
        <Muted>{row.about ?? ''}</Muted>
        {row.contact_phone ? <Button title={`${t('parts.call')} ${row.contact_phone}`} variant="ghost" onPress={() => void Linking.openURL(`tel:${row.contact_phone}`)} /> : null}
        {row.status === 'pending' || row.status === 'approved' ? (
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {REASONS.map((r) => <Chip key={r} label={tt(`parts.reason.${r}`)} selected={reason === r} onPress={() => setReason(r)} testID={`why-${r}`} />)}
          </View>
        ) : null}
        {decide.error ? <ErrorBanner error={decide.error} /> : null}
        {row.status === 'pending' || row.status === 'suspended' ? <Button title={row.status === 'suspended' ? t('parts.reinstate') : t('parts.approve')} testID={`approve-${row.id}`} loading={decide.isPending} onPress={() => decide.mutate('approve')} /> : null}
        {row.status === 'pending' ? <Button title={t('parts.reject')} variant="ghost" testID={`reject-${row.id}`} disabled={!reason} onPress={() => decide.mutate('reject')} /> : null}
        {row.status === 'approved' ? <Button title={t('parts.suspend')} variant="danger" testID={`suspend-${row.id}`} disabled={!reason} onPress={() => decide.mutate('suspend')} /> : null}
      </View>
    </Card>
  );
}
