'use client';

import { unwrap } from '@rekebo/api-client';
import { normalisePhone } from '@rekebo/validators';
import { useMutation } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useCategories, useDistricts } from '@/features/common/categories';
import { slugify } from '@/features/shop/slug';
import { problemRef } from '@/lib/api-errors';
import { getPosition } from '@/lib/geo';
import { apiLang } from '@/lib/public-client';

export interface OnboardDraft { name: string; slug: string; districtId: string; categoryIds: string[]; hint: string; ownerPhone: string; location: { lat: number; lng: number } | null }

export function validateOnboard(d: OnboardDraft): Record<string, string> {
  const e: Record<string, string> = {};
  if (d.name.trim().length < 2) e['name'] = 'name';
  if (d.slug.length < 3) e['slug'] = 'slug';
  if (!d.districtId) e['districtId'] = 'district';
  if (d.categoryIds.length < 1) e['categoryIds'] = 'categories';
  if (!normalisePhone(d.ownerPhone)) e['ownerPhone'] = 'phone';
  return e;
}

export function OnboardForm() {
  const t = useTranslations();
  const auth = useAuthManager();
  const router = useRouter();
  const districts = useDistricts();
  const cats = useCategories();
  const [d, setD] = useState<OnboardDraft>({ name: '', slug: '', districtId: '', categoryIds: [], hint: '', ownerPhone: '', location: null });
  const [slugTouched, setSlugTouched] = useState(false);
  const [show, setShow] = useState(false);
  const [geo, setGeo] = useState<'idle' | 'busy' | 'ok' | 'fail'>('idle');
  const errs = validateOnboard(d);
  const create = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/agent/onboard-business', {
      body: {
        owner_phone: normalisePhone(d.ownerPhone)!,
        business: { name: d.name.trim(), slug: d.slug, lang: apiLang(), admin_area_id: d.districtId, category_ids: d.categoryIds, address_hint: d.hint.trim() || null, location: d.location },
      },
    })),
    onSuccess: (r) => router.push(`/agent/${r.business_id}`),
  });
  const toggle = (id: string) => setD({ ...d, categoryIds: d.categoryIds.includes(id) ? d.categoryIds.filter((x) => x !== id) : d.categoryIds.length >= 8 ? d.categoryIds : [...d.categoryIds, id] });
  const ref = create.error ? problemRef(create.error) : null;

  async function locate() {
    setGeo('busy');
    const r = await getPosition();
    if (r.ok) { setD((p) => ({ ...p, location: { lat: r.lat, lng: r.lng } })); setGeo('ok'); } else setGeo('fail');
  }

  return (
    <form noValidate className="space-y-5" onSubmit={(e) => { e.preventDefault(); setShow(true); if (Object.keys(errs).length === 0) create.mutate(); }}>
      <Field label={t('agent.onboard.name')} value={d.name} error={show && errs['name'] ? t('agent.onboard.errors.name') : null} onChange={(e) => setD({ ...d, name: e.target.value, slug: slugTouched ? d.slug : slugify(e.target.value) })} />
      <Field label={t('agent.onboard.slug')} hint={t('agent.onboard.slugHint')} value={d.slug} autoCapitalize="none" error={show && errs['slug'] ? t('agent.onboard.errors.slug') : null} onChange={(e) => { setSlugTouched(true); setD({ ...d, slug: e.target.value.toLowerCase().replace(/\s+/g, '-') }); }} />
      <label className="block space-y-1 text-sm font-medium">{t('find.district')}
        <select value={d.districtId} onChange={(e) => setD({ ...d, districtId: e.target.value })} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
          <option value="">{t('catalogue.template.choose')}</option>
          {(districts.data ?? []).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
        </select>
        {show && errs['districtId'] ? <span role="alert" className="block text-sm text-danger">{t('agent.onboard.errors.district')}</span> : null}
      </label>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">{t('agent.onboard.categories')}</legend>
        <div className="flex flex-wrap gap-2">
          {(cats.data ?? []).filter((c) => c.leaf).map((c) => <button key={c.id} type="button" aria-pressed={d.categoryIds.includes(c.id)} onClick={() => toggle(c.id)} className={`min-h-12 rounded-full border px-4 text-sm ${d.categoryIds.includes(c.id) ? 'border-teal-600 bg-teal-50 font-semibold' : 'border-gray-300 bg-white'}`}>{c.name}</button>)}
        </div>
        {show && errs['categoryIds'] ? <p role="alert" className="text-sm text-danger">{t('agent.onboard.errors.categories')}</p> : null}
      </fieldset>
      <Field label={t('wizard.where.hintLabel')} value={d.hint} maxLength={120} onChange={(e) => setD({ ...d, hint: e.target.value })} />
      <div className="space-y-2">
        <Button type="button" variant="secondary" loading={geo === 'busy'} onClick={() => void locate()}>{d.location ? t('agent.gps.recapture') : t('agent.gps.capture')}</Button>
        {d.location ? <p className="text-sm text-leaf-900">{t('agent.gps.captured', { lat: d.location.lat.toFixed(5), lng: d.location.lng.toFixed(5) })}</p> : null}
        {geo === 'fail' ? <Alert kind="info">{t('agent.gps.failed')}</Alert> : null}
      </div>
      <Field label={t('agent.onboard.ownerPhone')} hint={t('agent.onboard.ownerPhoneHint')} inputMode="tel" value={d.ownerPhone} error={show && errs['ownerPhone'] ? t('auth.errors.phoneInvalid') : null} onChange={(e) => setD({ ...d, ownerPhone: e.target.value })} />
      {ref ? <Alert kind="error">{t(ref.key, ref.values)}</Alert> : null}
      <Button type="submit" loading={create.isPending}>{t('agent.onboard.submit')}</Button>
    </form>
  );
}
