'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useCategories } from '@/features/common/categories';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { input, label, Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';
import { CONDITIONS, type Condition, type ShopArrival } from './api';
import { ArrivalCard } from './card';

const EMPTY = { title: '', description: '', price: '', quantity: '1', sizes: '', category: '', model: '', dropAt: '' };

function Composer({ businessId, onDone }: { businessId: string; onDone: () => void }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const [f, setF] = useState(EMPTY);
  const [condition, setCondition] = useState<Condition>('new');
  const [later, setLater] = useState(false);
  const [photos, setPhotos] = useState<Photo[]>([]);
  // One key per draft: a retry after a dropped connection cannot publish it twice.
  const [key, setKey] = useState(() => crypto.randomUUID());
  const categories = useCategories();
  const models = useQuery({ queryKey: ['device-models'], staleTime: 3_600_000, queryFn: async () => unwrap(await auth.client.GET('/v1/device-models')) });
  const choices = (categories.data ?? []).filter((c) => c.leaf && (c.kind === 'device' || c.kind === 'product'));
  const chosen = choices.find((c) => c.id === f.category);
  const wearable = chosen?.kind === 'product';
  const set = (patch: Partial<typeof EMPTY>) => { publish.reset(); setF((old) => ({ ...old, ...patch })); };
  const publish = useMutation({
    mutationFn: async () =>
      unwrap(await auth.client.POST('/v1/businesses/{business_id}/arrivals', {
        params: { path: { business_id: businessId }, header: { 'Idempotency-Key': key }, query: { lang: lang as 'en' } },
        body: {
          category_id: f.category, device_model_id: wearable ? null : f.model || null,
          title: f.title, description: f.description, lang: lang as 'en', condition,
          price: Number(f.price), quantity: Number(f.quantity),
          sizes: wearable ? f.sizes.split(',').map((s) => s.trim()).filter(Boolean) : [],
          photo_ids: photos.map((p) => p.id),
          drops_at: later && f.dropAt ? new Date(f.dropAt).toISOString() : null,
        },
      })),
    onSuccess: () => { setF(EMPTY); setPhotos([]); setLater(false); setKey(crypto.randomUUID()); onDone(); },
  });
  const ready = f.title.trim().length >= 3 && Number(f.price) > 0 && f.category && photos.length > 0 && (!later || f.dropAt);
  // The model list is only for this kind of device.
  const fitting = (models.data ?? []).filter((m) => m.category_id === f.category);
  return (
    <form className="space-y-3 rounded-lg border border-gray-200 p-3" onSubmit={(e) => { e.preventDefault(); publish.mutate(); }}>
      <h2 className="text-lg font-semibold">{t('arrivals.shop.new')}</h2>
      <label className={label}>{t('arrivals.category')}
        <select className={input} required value={f.category} onChange={(e) => set({ category: e.target.value, model: '' })}>
          <option value="">{t('arrivals.shop.chooseCategory')}</option>
          {choices.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </label>
      <label className={label}>{t('arrivals.shop.name')}<input className={input} required minLength={3} maxLength={120} value={f.title} onChange={(e) => set({ title: e.target.value })} /></label>
      <label className={label}>{t('arrivals.conditionLabel')}
        <select className={input} value={condition} onChange={(e) => setCondition(e.target.value as Condition)}>
          {CONDITIONS.map((c) => <option key={c} value={c}>{t(`arrivals.condition.${c}`)}</option>)}
        </select>
      </label>
      <label className={label}>{t('arrivals.shop.price')}<input className={input} type="number" inputMode="numeric" required min={1} step={1} value={f.price} onChange={(e) => set({ price: e.target.value })} /></label>
      <label className={label}>{t('arrivals.shop.quantity')}<input className={input} type="number" inputMode="numeric" required min={0} max={10000} value={f.quantity} onChange={(e) => set({ quantity: e.target.value })} /></label>
      {wearable ? (
        <label className={label}>{t('arrivals.shop.sizes')}<input className={input} value={f.sizes} onChange={(e) => set({ sizes: e.target.value })} /></label>
      ) : fitting.length ? (
        <label className={label}>{t('arrivals.shop.model')}
          <select className={input} value={f.model} onChange={(e) => set({ model: e.target.value })}>
            <option value="">{t('arrivals.shop.none')}</option>
            {fitting.map((m) => <option key={m.id} value={m.id}>{`${m.brand} ${m.name}`}</option>)}
          </select>
        </label>
      ) : null}
      <label className={label}>{t('arrivals.shop.description')}<textarea className={`${input} min-h-24 py-2`} maxLength={800} value={f.description} onChange={(e) => set({ description: e.target.value })} /></label>
      <MultiPhoto auth={auth} purpose="arrival_photo" value={photos} onChange={setPhotos} max={4} label={t('arrivals.shop.photos')} />
      <label className="flex min-h-12 items-center gap-3"><input type="checkbox" className="size-5" checked={later} onChange={(e) => setLater(e.target.checked)} />{t('arrivals.shop.drop')}</label>
      {later ? <label className={label}>{t('arrivals.shop.dropAt')}<input className={input} type="datetime-local" required value={f.dropAt} onChange={(e) => set({ dropAt: e.target.value })} /></label> : null}
      <Problem error={publish.error} />
      {publish.isSuccess ? <Alert kind="success">{t('arrivals.shop.published')}</Alert> : null}
      <Button type="submit" loading={publish.isPending} disabled={!ready}>{t('arrivals.shop.publish')}</Button>
    </form>
  );
}

function Row({ businessId, row, manage, onChange }: { businessId: string; row: ShopArrival; manage: boolean; onChange: () => void }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const a = row.arrival;
  const [price, setPrice] = useState(String(a.price));
  const [quantity, setQuantity] = useState(String(a.quantity ?? 0));
  const [sure, setSure] = useState(false);
  const path = { business_id: businessId, arrival_id: a.id };
  const update = useMutation({
    mutationFn: async () => unwrap(await auth.client.PATCH('/v1/businesses/{business_id}/arrivals/{arrival_id}', { params: { path, query: { lang: lang as 'en' } }, body: { price: Number(price), quantity: Number(quantity) } })),
    onSuccess: onChange,
  });
  const remove = useMutation({
    mutationFn: async () => {
      const r = await auth.client.DELETE('/v1/businesses/{business_id}/arrivals/{arrival_id}', { params: { path } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: onChange,
  });
  return (
    <ArrivalCard item={a}>
      {row.status === 'hidden' ? <Alert kind="error">{t('arrivals.shop.hidden', { reason: row.hidden_reason ?? '' })}</Alert> : null}
      <p className="text-sm text-gray-600">{t('arrivals.shop.interest', { saved: row.saved, reminders: row.reminders })}</p>
      {manage ? (
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); update.mutate(); }}>
          <label className={label}>{t('arrivals.shop.price')}<input className={input} type="number" required min={1} value={price} onChange={(e) => { update.reset(); setPrice(e.target.value); }} /></label>
          <label className={label}>{t('arrivals.shop.quantity')}<input className={input} type="number" required min={0} max={10000} value={quantity} onChange={(e) => { update.reset(); setQuantity(e.target.value); }} /></label>
          <Problem error={update.error ?? remove.error} />
          {update.isSuccess ? <Alert kind="success">{t('arrivals.shop.updated')}</Alert> : null}
          <Button type="submit" variant="secondary" loading={update.isPending}>{t('arrivals.shop.update')}</Button>
          <Button type="button" variant={sure ? 'danger' : 'ghost'} onClick={() => (sure ? remove.mutate() : setSure(true))}>{t(sure ? 'arrivals.shop.removeConfirm' : 'arrivals.shop.remove')}</Button>
        </form>
      ) : null}
    </ArrivalCard>
  );
}

export function ShopArrivals({ businessId, manage }: { businessId: string; manage: boolean }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ['shop-arrivals', businessId, lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/businesses/{business_id}/arrivals', { params: { path: { business_id: businessId }, query: { lang: lang as 'en', ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: ['shop-arrivals', businessId] });
  const first = list.data?.pages[0];
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <section className="space-y-4">
      <h2 className="text-xl font-bold">{t('arrivals.shop.title')}</h2>
      <Problem error={list.error} />
      {first && manage ? (first.can_post ? <Composer businessId={businessId} onDone={refresh} /> : <Alert>{t('arrivals.shop.needVerified')}</Alert>) : null}
      {first && items.length === 0 ? <p className="text-gray-600">{t('arrivals.shop.empty')}</p> : null}
      {items.length ? <p className="text-sm text-gray-600">{t('arrivals.shop.interestNote')}</p> : null}
      {items.map((row) => <Row key={row.arrival.id} businessId={businessId} row={row} manage={manage} onChange={refresh} />)}
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('arrivals.loadMore')}</Button> : null}
    </section>
  );
}
