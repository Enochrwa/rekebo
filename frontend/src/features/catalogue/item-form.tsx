'use client';

import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useCategories } from '@/features/common/categories';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { MAX_ITEM_PHOTOS, draftToBody, emptyDraft, validateDraft, type ItemDraft } from './validation';

const TYPES = ['service', 'product', 'part', 'device'] as const;
const GRADES = ['new', 'like_new', 'good', 'fair', 'for_parts'] as const;

/** Full add / edit form. Photos are managed separately on edit (PUT photos), uploaded inline on add. */
export function ItemForm({ initial, withPhotos, submitLabel, onSubmit, pending, error }: {
  initial?: ItemDraft; withPhotos: boolean; submitLabel: string;
  onSubmit: (body: ReturnType<typeof draftToBody>) => void; pending: boolean; error: unknown;
}) {
  const t = useTranslations();
  const auth = useAuthManager();
  const cats = useCategories();
  const [d, setD] = useState<ItemDraft>(initial ?? emptyDraft());
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [show, setShow] = useState(false);
  const errs = validateDraft(d);
  const set = (p: Partial<ItemDraft>) => setD({ ...d, ...p });
  const physical = d.type !== 'service';
  const ref = error ? problemRef(error) : null;

  return (
    <form noValidate className="space-y-4" onSubmit={(e) => { e.preventDefault(); setShow(true); if (Object.keys(errs).length === 0) onSubmit(draftToBody(d, photos.map((p) => p.id), apiLang())); }}>
      <label className="block space-y-1 text-sm font-medium">
        {t('catalogue.type')}
        <select value={d.type} onChange={(e) => set({ type: e.target.value as ItemDraft['type'] })} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
          {TYPES.map((x) => <option key={x} value={x}>{t(`catalogue.types.${x}`)}</option>)}
        </select>
      </label>
      <label className="block space-y-1 text-sm font-medium">
        {t('catalogue.category')}
        <select value={d.categoryId} onChange={(e) => set({ categoryId: e.target.value })} aria-invalid={show && errs['categoryId'] ? true : undefined} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
          <option value="">{t('catalogue.template.choose')}</option>
          {(cats.data ?? []).filter((c) => c.leaf).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        {show && errs['categoryId'] ? <span role="alert" className="block text-sm text-danger">{t('problems.field.required')}</span> : null}
      </label>
      <Field label={t('catalogue.titleLabel')} value={d.title} maxLength={120} error={show && errs['title'] ? t('catalogue.titleShort') : null} onChange={(e) => set({ title: e.target.value })} />
      <label className="block space-y-1 text-sm font-medium">
        {t('catalogue.description')}
        <textarea value={d.description} maxLength={1000} rows={3} onChange={(e) => set({ description: e.target.value })} className="w-full rounded-lg border border-gray-300 bg-white p-3 text-base font-normal" />
      </label>
      <div className="grid grid-cols-2 gap-3">
        <Field label={t('catalogue.priceMin')} inputMode="numeric" value={d.price.min} onChange={(e) => set({ price: { ...d.price, min: e.target.value } })} />
        <Field label={t('catalogue.priceMax')} inputMode="numeric" value={d.price.max} onChange={(e) => set({ price: { ...d.price, max: e.target.value } })} />
      </div>
      {show && errs['price'] ? <Alert kind="error">{t('catalogue.priceInvalid')}</Alert> : null}
      {physical ? (
        <>
          <label className="block space-y-1 text-sm font-medium">
            {t('catalogue.grade')}
            <select value={d.grade} onChange={(e) => set({ grade: e.target.value })} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
              <option value="">{t('catalogue.gradeNone')}</option>
              {GRADES.map((g) => <option key={g} value={g}>{t(`duka.catalogue.grade.${g}`)}</option>)}
            </select>
          </label>
          <Field label={t('catalogue.stock')} inputMode="numeric" value={d.stock} error={show && errs['stock'] ? t('catalogue.stockInvalid') : null} onChange={(e) => set({ stock: e.target.value })} />
        </>
      ) : null}
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">{t('catalogue.attributes')}</legend>
        {d.attributes.map((a, i) => (
          <div key={i} className="grid grid-cols-[1fr_1fr_auto] gap-2">
            <input aria-label={t('catalogue.attrKey')} value={a.key} maxLength={30} onChange={(e) => set({ attributes: d.attributes.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)) })} className="min-h-12 rounded-lg border border-gray-300 px-2" />
            <input aria-label={t('catalogue.attrValue')} value={a.value} maxLength={60} onChange={(e) => set({ attributes: d.attributes.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)) })} className="min-h-12 rounded-lg border border-gray-300 px-2" />
            <button type="button" aria-label={t('common.cancel')} className="min-h-12 px-3 text-danger" onClick={() => set({ attributes: d.attributes.filter((_, j) => j !== i) })}>×</button>
          </div>
        ))}
        {d.attributes.length < 6 ? <Button type="button" variant="secondary" onClick={() => set({ attributes: [...d.attributes, { key: '', value: '' }] })}>{t('catalogue.addAttr')}</Button> : null}
      </fieldset>
      {withPhotos ? <MultiPhoto auth={auth} purpose="item_photo" value={photos} onChange={setPhotos} max={MAX_ITEM_PHOTOS} label={t('catalogue.photos')} /> : null}
      <label className="flex min-h-12 items-center gap-3 text-base">
        <input type="checkbox" className="size-5 accent-teal-600" checked={d.status === 'active'} onChange={(e) => set({ status: e.target.checked ? 'active' : 'draft' })} />
        {t('catalogue.publishNow')}
      </label>
      {ref ? <Alert kind="error">{t(ref.key, ref.values)}</Alert> : null}
      <Button type="submit" loading={pending}>{submitLabel}</Button>
    </form>
  );
}
