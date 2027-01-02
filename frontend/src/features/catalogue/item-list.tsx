'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { pickVariant, priceRange } from '@/lib/format';
import { freshnessClass, freshnessInfo } from '@/lib/freshness';
import { apiLang } from '@/lib/public-client';
import type { ItemOut } from './validation';

const STATUSES = ['', 'active', 'draft', 'hidden'] as const;
const TYPES = ['', 'service', 'product', 'part', 'device'] as const;

export function ItemList({ businessId, now = () => new Date() }: { businessId: string; now?: () => Date }) {
  const t = useTranslations();
  const locale = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [status, setStatus] = useState<(typeof STATUSES)[number]>('');
  const [type, setType] = useState<(typeof TYPES)[number]>('');
  const [draftQ, setDraftQ] = useState('');
  const [q, setQ] = useState('');
  const key = ['items', businessId, status, type, q];

  const items = useInfiniteQuery({
    queryKey: key,
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/businesses/{business_id}/items', {
        params: { path: { business_id: businessId }, query: { ...(status ? { status: [status] } : {}), ...(type ? { type } : {}), ...(q ? { q } : {}), ...(pageParam ? { cursor: pageParam } : {}), limit: 20, lang: apiLang() } },
      })),
    getNextPageParam: (l) => l.next_cursor ?? undefined,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ['items', businessId] });
  const path = { business_id: businessId };
  const confirm = useMutation({ mutationFn: async (id: string) => unwrap(await auth.client.POST('/v1/businesses/{business_id}/items/{item_id}/confirm', { params: { path: { ...path, item_id: id } } })), onSuccess: refresh });
  const confirmAll = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/items/confirm-all', { params: { path } })), onSuccess: refresh });
  const archive = useMutation({
    mutationFn: async (id: string) => {
      const r = await auth.client.DELETE('/v1/businesses/{business_id}/items/{item_id}', { params: { path: { ...path, item_id: id } } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: refresh,
  });
  const stock = useMutation({
    mutationFn: async (v: { id: string; stock: number | null }) => unwrap(await auth.client.PUT('/v1/businesses/{business_id}/items/{item_id}/stock', { params: { path: { ...path, item_id: v.id } }, body: { stock: v.stock } })),
    onSuccess: refresh,
  });

  const list = items.data?.pages.flatMap((p) => p.items) ?? [];
  const err = confirm.error ?? confirmAll.error ?? archive.error ?? stock.error;
  const nowDate = now();

  return (
    <div className="space-y-4">
      <div className="flex gap-2">
        <Link href={`/shop/${businessId}/catalogue/new`} className="rk-btn rk-btn-primary flex-1">{t('catalogue.add')}</Link>
        <div className="flex-1"><Button variant="secondary" loading={confirmAll.isPending} onClick={() => confirmAll.mutate()}>{t('catalogue.confirmAll')}</Button></div>
      </div>
      {confirmAll.isSuccess ? <Alert kind="success">{t('catalogue.confirmedAll')}</Alert> : null}

      <form role="search" className="grid grid-cols-2 gap-2" onSubmit={(e) => { e.preventDefault(); setQ(draftQ.trim()); }}>
        <input aria-label={t('catalogue.search')} placeholder={t('catalogue.search')} type="search" value={draftQ} onChange={(e) => setDraftQ(e.target.value)} className="rk-input" />
        <select aria-label={t('catalogue.filterStatus')} value={status} onChange={(e) => setStatus(e.target.value as typeof status)} className="rk-input">
          {STATUSES.map((s) => <option key={s} value={s}>{s ? t(`catalogue.status.${s}`) : t('catalogue.allStatuses')}</option>)}
        </select>
        <select aria-label={t('catalogue.filterType')} value={type} onChange={(e) => setType(e.target.value as typeof type)} className="rk-input">
          {TYPES.map((s) => <option key={s} value={s}>{s ? t(`catalogue.types.${s}`) : t('catalogue.allTypes')}</option>)}
        </select>
      </form>

      {err ? <Alert kind="error">{t(problemRef(err).key, problemRef(err).values)}</Alert> : null}
      {items.isPending ? <p role="status" className="text-[var(--text-muted)]">…</p> : null}
      {items.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {items.isSuccess && list.length === 0 ? <p className="rounded-2xl border border-dashed border-[var(--border)] p-6 text-center text-[var(--text-muted)]">{t('catalogue.empty')}</p> : null}

      <ul className="rk-tickets">
        {list.map((it) => <Row key={it.id} it={it} businessId={businessId} t={t} locale={locale} now={nowDate} onConfirm={() => confirm.mutate(it.id)} onArchive={() => { if (window.confirm(t('catalogue.archiveConfirm'))) archive.mutate(it.id); }} onStock={(s) => stock.mutate({ id: it.id, stock: s })} />)}
      </ul>
      {items.hasNextPage ? <Button variant="secondary" loading={items.isFetchingNextPage} onClick={() => void items.fetchNextPage()}>{t('find.loadMore')}</Button> : null}
    </div>
  );
}

function Row({ it, businessId, t, locale, now, onConfirm, onArchive, onStock }: {
  it: ItemOut; businessId: string; t: ReturnType<typeof useTranslations>; locale: string; now: Date;
  onConfirm: () => void; onArchive: () => void; onStock: (s: number | null) => void;
}) {
  const f = freshnessInfo(it.freshness, it.last_confirmed_at, now, locale);
  const img = pickVariant(it.photos[0]?.variants, ['w480']);
  const [stock, setStock] = useState(it.stock == null ? '' : String(it.stock));
  const physical = it.type !== 'service';
  return (
    <li className="rk-card flex flex-col gap-3">
      <div className="flex gap-3">
        {img ? <img src={img.url} alt="" width={72} height={54} loading="lazy" className="size-20 shrink-0 rounded-2xl object-cover" /> : <div aria-hidden className="size-20 shrink-0 rounded-2xl bg-[var(--muted)]" />}
        <div className="min-w-0 flex-1">
          <Link href={`/shop/${businessId}/catalogue/${it.id}`} className="font-semibold hover:underline">{it.title}</Link>
          <p className="text-sm text-[var(--text-muted)]">{t(`catalogue.types.${it.type}`)} · {it.category.name} · {t(`catalogue.status.${it.status}`)}</p>
          <p className="text-xl font-bold">{priceRange(it.price_min, it.price_max, locale) ?? t('catalogue.noPrice')}</p>
        </div>
      </div>
      <p className="flex flex-wrap items-center gap-2 text-xs"><span className={`rounded-full px-2 py-0.5 ${freshnessClass[f.tone]}`}>{t(f.key, f.values)}</span></p>
      <div className="mt-auto flex flex-wrap items-end gap-2">
        <button type="button" onClick={onConfirm} className="min-h-12 rounded-2xl bg-leaf-700 px-3 text-sm font-semibold text-white">{t('catalogue.stillCorrect')}</button>
        {physical ? (
          <form className="flex items-end gap-1" onSubmit={(e) => { e.preventDefault(); onStock(stock.trim() === '' ? null : Number(stock)); }}>
            <label className="text-xs text-[var(--text-muted)]">{t('catalogue.stock')}
              <input inputMode="numeric" value={stock} onChange={(e) => setStock(e.target.value.replace(/\D/g, ''))} className="rk-input" />
            </label>
            <button type="submit" className="rk-btn rk-btn-secondary">{t('catalogue.saveStock')}</button>
          </form>
        ) : null}
        <Link href={`/shop/${businessId}/catalogue/${it.id}`} className="rk-btn rk-btn-secondary">{t('catalogue.edit')}</Link>
        <button type="button" onClick={onArchive} className="min-h-12 px-2 text-sm text-danger underline">{t('catalogue.archive')}</button>
      </div>
    </li>
  );
}
