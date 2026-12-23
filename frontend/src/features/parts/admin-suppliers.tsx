'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { input, label, Problem } from './common';

type Row = components['schemas']['AdminSupplierOut'];
type Decision = components['schemas']['SupplierDecisionIn'];
const TABS = ['pending', 'approved', 'suspended', 'rejected'] as const;
const REASONS = ['incomplete', 'not_a_parts_seller', 'unreachable', 'policy', 'other'] as const;

export function AdminSuppliers() {
  const tt = useTranslations('parts');
  const tr = useTranslations();
  const auth = useAuthManager();
  const [tab, setTab] = useState<(typeof TABS)[number]>('pending');
  const list = useInfiniteQuery({
    queryKey: ['admin', 'suppliers', tab],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/admin/suppliers', { params: { query: { status: tab, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2" role="group" aria-label={tr('admin.nav.suppliers')}>
        {TABS.map((s) => <Button key={s} className="w-auto" variant={tab === s ? 'primary' : 'secondary'} aria-pressed={tab === s} onClick={() => setTab(s)}>{tt(`tab.${s}`)}</Button>)}
      </div>
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <p className="text-gray-600">{tt('queueEmpty')}</p> : null}
      <ul className="space-y-3">{items.map((row) => <Supplier key={row.id} row={row} />)}</ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{tr('requests.loadMore')}</Button> : null}
    </div>
  );
}

function Supplier({ row }: { row: Row }) {
  const tt = useTranslations('parts');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [reason, setReason] = useState<(typeof REASONS)[number] | ''>('');
  const decide = useMutation({
    mutationFn: async (action: Decision['action']) =>
      unwrap(await auth.client.POST('/v1/admin/suppliers/{supplier_id}/decision', { params: { path: { supplier_id: row.id } }, body: { action, reason: action === 'approve' ? null : reason || null } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'suppliers'] }),
  });
  const can = { approve: row.status === 'pending' || row.status === 'suspended', reject: row.status === 'pending', suspend: row.status === 'approved' };
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3">
      <p className="font-semibold"><a className="underline" href={`/${row.slug}`}>{row.business_name}</a> · {tr(`duka.tier.${row.verification_tier}` as never)}</p>
      <p className="text-sm">{row.about}</p>
      <p className="text-sm text-gray-600">{row.contact_phone ? <a className="underline" href={`tel:${row.contact_phone}`}>{row.contact_phone}</a> : null}{row.delivery_note ? ` · ${row.delivery_note}` : ''}</p>
      {can.reject || can.suspend ? (
        <label className={label}>{tr('problems.supplier.reason_required')}
          <select className={input} value={reason} onChange={(e) => setReason(e.target.value as typeof reason)}>
            <option value="">—</option>
            {REASONS.map((r) => <option key={r} value={r}>{tt(`reason.${r}`)}</option>)}
          </select>
        </label>
      ) : null}
      <Problem error={decide.error} />
      {can.approve ? <Button loading={decide.isPending} onClick={() => decide.mutate('approve')}>{row.status === 'suspended' ? tt('reinstate') : tt('approve')}</Button> : null}
      {can.reject ? <Button variant="ghost" disabled={!reason} onClick={() => decide.mutate('reject')}>{tt('reject')}</Button> : null}
      {can.suspend ? <Button variant="danger" disabled={!reason} onClick={() => decide.mutate('suspend')}>{tt('suspend')}</Button> : null}
    </li>
  );
}
