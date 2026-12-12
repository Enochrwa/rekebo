'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { problemRef } from '@/lib/api-errors';
import { pickVariant } from '@/lib/format';
import { apiLang } from '@/lib/public-client';
import { ItemForm } from './item-form';
import { TemplateFlow } from './template-flow';
import { MAX_ITEM_PHOTOS, type ItemDraft, type ItemOut } from './validation';

export function NewItem({ businessId }: { businessId: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const [mode, setMode] = useState<'template' | 'custom'>('template');
  const done = async () => { await qc.invalidateQueries({ queryKey: ['items', businessId] }); router.push(`/shop/${businessId}/catalogue`); };
  const create = useMutation({
    mutationFn: async (body: Record<string, unknown>) =>
      unwrap(await auth.client.POST('/v1/businesses/{business_id}/items', { params: { path: { business_id: businessId } }, body: body as never })),
    onSuccess: done,
  });
  return (
    <main className="space-y-4 p-6 pb-16">
      <Link href={`/shop/${businessId}/catalogue`} className="text-sm text-teal-700 underline">{t('catalogue.back')}</Link>
      <h2 className="text-xl font-bold">{t('catalogue.add')}</h2>
      <div role="tablist" aria-label={t('catalogue.add')} className="grid grid-cols-2 gap-2">
        {(['template', 'custom'] as const).map((m) => (
          <button key={m} role="tab" aria-selected={mode === m} type="button" onClick={() => setMode(m)} className={`min-h-12 rounded-lg px-2 text-sm font-semibold ${mode === m ? 'bg-teal-600 text-white' : 'bg-gray-100'}`}>{t(`catalogue.modes.${m}`)}</button>
        ))}
      </div>
      {mode === 'template' ? (
        <TemplateFlow
          submit={async (body) => unwrap(await auth.client.POST('/v1/businesses/{business_id}/items/from-template', { params: { path: { business_id: businessId } }, body }))}
          onDone={() => void done()}
        />
      ) : (
        <ItemForm withPhotos submitLabel={t('catalogue.create')} pending={create.isPending} error={create.error} onSubmit={(b) => create.mutate(b)} />
      )}
    </main>
  );
}

const toDraft = (it: ItemOut): ItemDraft => ({
  type: it.type, categoryId: it.category.id, title: it.title, description: it.description ?? '', grade: it.grade ?? '',
  price: { min: it.price_min == null ? '' : String(it.price_min), max: it.price_max == null ? '' : String(it.price_max) },
  stock: it.stock == null ? '' : String(it.stock), status: it.status === 'draft' ? 'draft' : 'active',
  attributes: Object.entries(it.attributes).map(([key, value]) => ({ key, value })),
});

export function EditItem({ businessId, itemId }: { businessId: string; itemId: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId, item_id: itemId };
  const item = useQuery({
    queryKey: ['item', businessId, itemId],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/items/{item_id}', { params: { path, query: { lang: apiLang() } } })),
  });
  const saved = (it: unknown) => { qc.setQueryData(['item', businessId, itemId], it); void qc.invalidateQueries({ queryKey: ['items', businessId] }); };
  const patch = useMutation({
    mutationFn: async (b: Record<string, unknown>) => {
      const body = { ...b };
      delete body['type'];
      delete body['photo_media_ids'];
      return unwrap(await auth.client.PATCH('/v1/businesses/{business_id}/items/{item_id}', { params: { path }, body: body as never }));
    },
    onSuccess: saved,
  });
  const photoMut = useMutation({
    mutationFn: async (ids: string[]) => unwrap(await auth.client.PUT('/v1/businesses/{business_id}/items/{item_id}/photos', { params: { path }, body: { media_ids: ids } })),
    onSuccess: saved,
  });
  const [photos, setPhotos] = useState<Photo[] | null>(null);
  if (item.isError) return <main className="p-6"><Alert kind="error">{t('errors.generic')}</Alert></main>;
  if (!item.data) return <div role="status" aria-busy="true" className="p-6 text-gray-600">…</div>;
  const current = photos ?? item.data.photos.map((p) => ({ id: p.id, previewUrl: pickVariant(p.variants, ['w480'])?.url ?? '' }));
  const pr = photoMut.error ? problemRef(photoMut.error) : null;
  return (
    <main className="space-y-8 p-6 pb-16">
      <Link href={`/shop/${businessId}/catalogue`} className="text-sm text-teal-700 underline">{t('catalogue.back')}</Link>
      <h2 className="text-xl font-bold">{item.data.title}</h2>
      {patch.isSuccess ? <Alert kind="success">{t('catalogue.saved')}</Alert> : null}
      <ItemForm key={item.data.updated_at} initial={toDraft(item.data)} withPhotos={false} submitLabel={t('catalogue.save')} pending={patch.isPending} error={patch.error} onSubmit={(b) => patch.mutate(b)} />
      <section aria-labelledby="ph-h" className="space-y-3">
        <h3 id="ph-h" className="text-lg font-semibold">{t('catalogue.managePhotos')}</h3>
        <MultiPhoto auth={auth} purpose="shop_photo" value={current} onChange={setPhotos} max={MAX_ITEM_PHOTOS} label={t('catalogue.photos')} />
        {pr ? <Alert kind="error">{t(pr.key, pr.values)}</Alert> : null}
        {photoMut.isSuccess ? <Alert kind="success">{t('catalogue.saved')}</Alert> : null}
        <Button variant="secondary" loading={photoMut.isPending} disabled={photos === null} onClick={() => photoMut.mutate(current.map((p) => p.id), { onSuccess: () => setPhotos(null) })}>{t('catalogue.savePhotos')}</Button>
      </section>
    </main>
  );
}
