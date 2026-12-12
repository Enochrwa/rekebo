'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';

export function KitBatches() {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [count, setCount] = useState('20');
  const [batch, setBatch] = useState('');
  const [status, setStatus] = useState('');
  const n = Number(count);
  const validCount = Number.isInteger(n) && n >= 1 && n <= 200;
  const list = useInfiniteQuery({
    queryKey: ['admin', 'kits', status],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/admin/qr-kits', { params: { query: { ...(status ? { status: status as 'void' } : {}), ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? undefined,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ['admin'] });
  const mint = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/admin/qr-kits', { body: { count: n, batch: batch.trim() || null } })), onSuccess: refresh });
  const voidKit = useMutation({ mutationFn: async (code: string) => unwrap(await auth.client.POST('/v1/admin/qr-kits/{code}/void', { params: { path: { code } } })), onSuccess: refresh });
  const rows = list.data?.pages.flatMap((p) => p.items) ?? [];
  const err = mint.error ?? voidKit.error;
  const ref = err ? problemRef(err) : null;
  return (
    <div className="space-y-6">
      <form className="space-y-3 rounded-lg border border-gray-200 bg-white p-4" onSubmit={(e) => { e.preventDefault(); if (validCount) mint.mutate(); }}>
        <h2 className="text-lg font-semibold">{t('admin.kits.mint')}</h2>
        <Field label={t('admin.kits.count')} inputMode="numeric" value={count} error={!validCount ? t('admin.kits.countHint') : null} onChange={(e) => setCount(e.target.value)} />
        <Field label={t('admin.kits.batch')} value={batch} maxLength={40} onChange={(e) => setBatch(e.target.value)} />
        <Button type="submit" loading={mint.isPending} disabled={!validCount}>{t('admin.kits.mintBtn')}</Button>
      </form>
      {mint.isSuccess ? <Alert kind="success">{t('admin.kits.minted', { count: mint.data.length })}</Alert> : null}
      {ref ? <Alert kind="error">{t(ref.key, ref.values)}</Alert> : null}
      <label className="block space-y-1 text-sm font-medium">{t('admin.kits.filter')}
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
          <option value="">{t('admin.kits.all')}</option>
          {['available', 'assigned', 'void'].map((s) => <option key={s} value={s}>{t(`admin.kits.status.${s}`)}</option>)}
        </select>
      </label>
      <ul className="space-y-2">
        {rows.map((k) => (
          <li key={k.id} className="flex items-center justify-between gap-2 rounded-lg border border-gray-200 bg-white p-3">
            <span><span className="font-mono text-lg font-bold tracking-wider">{k.code}</span><span className="block text-sm text-gray-600">{t(`admin.kits.status.${k.status}`)}{k.batch ? ` · ${k.batch}` : ''}</span></span>
            {k.status !== 'void' ? <button type="button" className="min-h-12 px-2 text-danger underline" onClick={() => { if (window.confirm(t('admin.kits.voidConfirm', { code: k.code }))) voidKit.mutate(k.code); }}>{t('admin.kits.void')}</button> : null}
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" loading={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>{t('find.loadMore')}</Button> : null}
    </div>
  );
}
