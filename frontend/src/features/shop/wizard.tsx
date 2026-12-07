'use client';

import { ApiError, messageFor, unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useEffect, useMemo, useReducer, useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { siteUrl } from '@/lib/env';
import { HoursEditor } from './hours-editor';
import { ImageSlot } from './image-slot';
import { shopUrl, whatsappShare } from './share';
import { SLUG_RE, slugErrorKey } from './slug';
import {
  MAX_CATEGORIES, MAX_PHOTOS, STEPS, buildCreateBody, initialState, reducer, stepError,
  type SlugStatus, type WizardState,
} from './wizard-state';

type Lang = WizardState['lang'];

export function ShopWizard() {
  const t = useTranslations();
  const locale = useLocale() as Lang;
  const auth = useAuthManager();
  const [s, dispatch] = useReducer(reducer, locale, initialState);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<{ id: string; slug: string; name: string } | null>(null);
  const [locating, setLocating] = useState<'idle' | 'busy' | 'denied'>('idle');
  const attempt = useRef<{ body: string; key: string } | null>(null);
  const step = STEPS[s.step]!;
  const set = (patch: Partial<WizardState>) => dispatch({ type: 'patch', patch });

  // ---- live slug availability ----
  // Local rules answer instantly; only the server's answer (keyed by the slug it was for) lives in
  // state, so a slow response for an old slug can never be shown for the current one.
  const [remote, setRemote] = useState<{ slug: string; status: SlugStatus } | null>(null);
  const localProblem: SlugStatus | null = !s.slug ? 'idle'
    : s.slug.length < 3 || s.slug.length > 32 ? 'slug.length'
    : !SLUG_RE.test(s.slug) ? 'slug.format' : null;
  const slugStatus: SlugStatus = localProblem ?? (remote?.slug === s.slug ? remote.status : 'checking');
  useEffect(() => {
    if (localProblem) return;
    const slug = s.slug;
    const timer = setTimeout(async () => {
      try {
        const r = unwrap(await auth.client.GET('/v1/businesses/slug-check', { params: { query: { slug } } }));
        setRemote({ slug, status: r.available ? 'available' : ((r.reason as SlugStatus) ?? 'slug.format') });
      } catch {
        setRemote({ slug, status: 'idle' });
      }
    }, 400);
    return () => clearTimeout(timer);
  }, [s.slug, localProblem, auth]);

  // ---- reference data ----
  const provinces = useQuery({
    queryKey: ['areas', 'province', locale],
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin-areas', { params: { query: { level: 'province', lang: locale } } })),
    staleTime: 3_600_000,
  });
  const districts = useQuery({
    queryKey: ['areas', 'districts', s.provinceId, locale],
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin-areas', { params: { query: { parent_id: s.provinceId, lang: locale } } })),
    enabled: !!s.provinceId,
    staleTime: 3_600_000,
  });
  const sectors = useQuery({
    queryKey: ['areas', 'sectors', s.districtId, locale],
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin-areas', { params: { query: { parent_id: s.districtId, level: 'sector', lang: locale } } })),
    enabled: !!s.districtId,
    staleTime: 3_600_000,
  });
  const categories = useQuery({
    queryKey: ['categories', locale],
    queryFn: async () => unwrap(await auth.client.GET('/v1/categories', { params: { query: { lang: locale } } })),
    enabled: step === 'services' || step === 'review',
    staleTime: 3_600_000,
  });
  const categoryTree = categories.data;
  const categoryName = useMemo(() => {
    const m = new Map<string, string>();
    const walk = (nodes: NonNullable<typeof categoryTree>) => nodes.forEach((n) => { m.set(n.id, n.name); walk(n.children ?? []); });
    if (categoryTree) walk(categoryTree);
    return m;
  }, [categoryTree]);

  const blocked = stepError(step, s, slugStatus);
  const slugMessage =
    slugStatus === 'checking' ? t('wizard.basics.slugChecking')
    : slugStatus === 'available' ? t('wizard.basics.slugAvailable')
    : slugStatus.startsWith('slug.') ? t(slugErrorKey(slugStatus)) : null;

  function locate() {
    if (!navigator.geolocation) return setLocating('denied');
    setLocating('busy');
    navigator.geolocation.getCurrentPosition(
      (p) => { set({ location: { lat: +p.coords.latitude.toFixed(5), lng: +p.coords.longitude.toFixed(5) } }); setLocating('idle'); },
      () => setLocating('denied'),
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 60_000 },
    );
  }

  async function publish() {
    setBusy(true);
    setError(null);
    const body = buildCreateBody(s);
    const json = JSON.stringify(body);
    // Same body ⇒ same Idempotency-Key, so a retry after a dropped connection cannot create two shops.
    if (attempt.current?.body !== json) attempt.current = { body: json, key: `shop-${crypto.randomUUID()}` };
    try {
      const shop = unwrap(
        await auth.client.POST('/v1/businesses', {
          params: { query: { lang: locale }, header: { 'Idempotency-Key': attempt.current.key } },
          body: body as never,
        }),
      );
      setCreated({ id: shop.id, slug: shop.slug, name: shop.name });
    } catch (e) {
      if (e instanceof ApiError) {
        if (e.code === 'business.slug_taken') { setRemote({ slug: s.slug, status: 'slug.taken' }); dispatch({ type: 'goto', step: 0 }); return setError(t('wizard.errors.slugTaken')); }
        if (e.code === 'business.limit_reached') return setError(t('wizard.errors.limitReached'));
        if (e.code === 'media.invalid_reference') return setError(t('wizard.errors.mediaInvalid'));
        if (e.fieldErrors.some((f) => f.code === 'location.out_of_country')) return setError(t('wizard.errors.locationOutside'));
        if (e.fieldErrors.some((f) => f.code === 'location.area_mismatch')) { dispatch({ type: 'goto', step: 1 }); return setError(t('wizard.errors.areaMismatch')); }
      }
      setError(t(messageFor(e).key, messageFor(e).values));
    } finally {
      setBusy(false);
    }
  }

  // ------------------------------------------------------------------ done
  if (created) return <Done shop={created} />;

  return (
    <form onSubmit={(e) => { e.preventDefault(); if (step === 'review') void publish(); else if (!blocked) dispatch({ type: 'goto', step: s.step + 1 }); }} className="space-y-6" noValidate>
      <header className="space-y-2">
        <h1 className="text-2xl font-bold">{t('wizard.title')}</h1>
        <p className="text-sm text-gray-600" aria-live="polite">
          {t('wizard.stepOf', { current: s.step + 1, total: STEPS.length })} · {t(`wizard.steps.${step}`)}
        </p>
        <div role="progressbar" aria-valuemin={1} aria-valuemax={STEPS.length} aria-valuenow={s.step + 1} className="h-2 overflow-hidden rounded-full bg-gray-200">
          <div className="h-full bg-teal-600 transition-all" style={{ width: `${((s.step + 1) / STEPS.length) * 100}%` }} />
        </div>
      </header>

      {step === 'basics' ? (
        <section className="space-y-4">
          <Field label={t('wizard.basics.nameLabel')} placeholder={t('wizard.basics.namePlaceholder')} maxLength={80} autoFocus value={s.name} onChange={(e) => dispatch({ type: 'name', name: e.target.value })} />
          <Field
            label={t('wizard.basics.slugLabel')} hint={t('wizard.basics.slugHint')} autoCapitalize="none" autoCorrect="off" spellCheck={false} maxLength={32}
            value={s.slug} onChange={(e) => dispatch({ type: 'slug', slug: e.target.value })}
            error={slugStatus.startsWith('slug.') ? slugMessage : null}
          />
          {s.slug ? (
            <p className="-mt-2 break-all font-mono text-sm text-gray-600" aria-live="polite">
              {shopUrl(siteUrl(), s.slug)} {slugStatus === 'available' || slugStatus === 'checking' ? <span className={slugStatus === 'available' ? 'text-leaf-700' : ''}>· {slugMessage}</span> : null}
            </p>
          ) : null}
          <div className="space-y-1">
            <label htmlFor="story" className="block text-sm font-medium text-gray-800">{t('wizard.basics.storyLabel')}</label>
            <textarea id="story" rows={3} maxLength={600} placeholder={t('wizard.basics.storyPlaceholder')} value={s.story} onChange={(e) => set({ story: e.target.value })} className="w-full rounded-lg border border-gray-300 p-3" />
          </div>
          <div className="space-y-1">
            <label htmlFor="lang" className="block text-sm font-medium text-gray-800">{t('wizard.basics.langLabel')}</label>
            <select id="lang" value={s.lang} onChange={(e) => set({ lang: e.target.value as Lang })} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3">
              {(['rw', 'en', 'fr'] as const).map((l) => <option key={l} value={l}>{t(`account.languages.${l}`)}</option>)}
            </select>
          </div>
        </section>
      ) : null}

      {step === 'where' ? (
        <section className="space-y-4">
          <Select label={t('wizard.where.provinceLabel')} value={s.provinceId} placeholder={t('wizard.where.choose')} options={provinces.data?.map((p) => [p.id, p.name]) ?? []} onChange={(v) => set({ provinceId: v, districtId: '', sectorId: '' })} />
          <Select label={t('wizard.where.districtLabel')} value={s.districtId} placeholder={t('wizard.where.choose')} disabled={!s.provinceId} options={districts.data?.map((d) => [d.id, d.name]) ?? []} onChange={(v) => set({ districtId: v, sectorId: '' })} />
          {(sectors.data ?? []).length > 0 ? (
            <Select label={t('wizard.where.sectorLabel')} value={s.sectorId} placeholder={t('wizard.where.choose')} options={sectors.data!.map((x) => [x.id, x.name])} onChange={(v) => set({ sectorId: v })} />
          ) : null}
          <Field label={t('wizard.where.hintLabel')} placeholder={t('wizard.where.hintPlaceholder')} maxLength={160} value={s.hint} onChange={(e) => set({ hint: e.target.value })} />
          <div className="space-y-2">
            {s.location ? (
              <div className="flex items-center justify-between rounded-lg border border-leaf-500 bg-leaf-50 p-3 text-sm">
                <span>{t('wizard.where.located')} · {s.location.lat}, {s.location.lng}</span>
                <button type="button" className="underline" onClick={() => set({ location: null })}>{t('wizard.where.clearLocation')}</button>
              </div>
            ) : (
              <Button type="button" variant="secondary" loading={locating === 'busy'} onClick={locate}>
                {locating === 'busy' ? t('wizard.where.locating') : t('wizard.where.locate')}
              </Button>
            )}
            {locating === 'denied' ? <Alert>{t('wizard.where.locateDenied')}</Alert> : null}
          </div>
        </section>
      ) : null}

      {step === 'services' ? (
        <section className="space-y-4">
          <p className="text-gray-700">{t('wizard.services.intro', { max: MAX_CATEGORIES })}</p>
          <p className="text-sm text-gray-600" aria-live="polite">{t('wizard.services.selected', { count: s.categoryIds.length })}</p>
          {categories.isError ? <Alert kind="error">{t('auth.errors.network')}</Alert> : null}
          {(categories.data ?? []).map((group) => (
            <fieldset key={group.id} className="space-y-1">
              <legend className="font-semibold">{group.name}</legend>
              <div className="flex flex-wrap gap-2">
                {[group, ...(group.children ?? [])].map((c) => {
                  const on = s.categoryIds.includes(c.id);
                  return (
                    <button key={c.id} type="button" aria-pressed={on} disabled={!on && s.categoryIds.length >= MAX_CATEGORIES} onClick={() => dispatch({ type: 'toggleCategory', id: c.id })}
                      className={`min-h-10 rounded-full border px-3 text-sm ${on ? 'border-teal-600 bg-teal-600 text-white' : 'border-gray-300 bg-white'} disabled:opacity-40`}>
                      {c.name}
                    </button>
                  );
                })}
              </div>
            </fieldset>
          ))}
        </section>
      ) : null}

      {step === 'look' ? (
        <section className="space-y-6">
          <p className="text-gray-700">{t('wizard.look.intro')}</p>
          <ImageSlot auth={auth} square purpose="shop_logo" label={t('wizard.look.logo')} value={s.logo} onChange={(m) => set({ logo: m })} />
          <ImageSlot auth={auth} purpose="shop_cover" label={t('wizard.look.cover')} value={s.cover} onChange={(m) => set({ cover: m })} />
          <div className="space-y-3">
            <p className="text-sm font-medium text-gray-800">{t('wizard.look.photos', { max: MAX_PHOTOS })}</p>
            {Array.from({ length: Math.min(s.photos.length + 1, MAX_PHOTOS) }, (_, i) => (
              <ImageSlot key={i} auth={auth} purpose="shop_photo" label={`#${i + 1}`} value={s.photos[i] ?? null}
                onChange={(m) => set({ photos: m ? [...s.photos.slice(0, i), m, ...s.photos.slice(i + 1)] : s.photos.filter((_, j) => j !== i) })} />
            ))}
          </div>
        </section>
      ) : null}

      {step === 'contact' ? (
        <section className="space-y-4">
          <Alert>{t('wizard.contact.publicNote')}</Alert>
          <Field label={t('wizard.contact.phoneLabel')} type="tel" inputMode="tel" autoComplete="tel" value={s.phone} onChange={(e) => set({ phone: e.target.value })} />
          <Checkbox checked={s.sameWhatsapp} onChange={(e) => set({ sameWhatsapp: e.target.checked })} label={t('wizard.contact.sameAsPhone')} />
          {!s.sameWhatsapp ? <Field label={t('wizard.contact.whatsappLabel')} type="tel" inputMode="tel" value={s.whatsapp} onChange={(e) => set({ whatsapp: e.target.value })} /> : null}
          <HoursEditor value={s.schedule} onChange={(schedule) => set({ schedule })} />
        </section>
      ) : null}

      {step === 'review' ? (
        <section className="space-y-4">
          <p className="text-gray-700">{t('wizard.review.intro')}</p>
          <dl className="divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white">
            <Row label={t('wizard.steps.basics')} step={0} onEdit={(n) => dispatch({ type: 'goto', step: n })} edit={t('wizard.review.edit')}>{s.name} · {shopUrl(siteUrl(), s.slug)}</Row>
            <Row label={t('wizard.steps.where')} step={1} onEdit={(n) => dispatch({ type: 'goto', step: n })} edit={t('wizard.review.edit')}>
              {(sectors.data?.find((x) => x.id === s.sectorId) ?? districts.data?.find((d) => d.id === s.districtId))?.name}{s.hint ? ` · ${s.hint}` : ''}{s.location ? ' · 📍' : ''}
            </Row>
            <Row label={t('wizard.steps.services')} step={2} onEdit={(n) => dispatch({ type: 'goto', step: n })} edit={t('wizard.review.edit')}>{s.categoryIds.map((id) => categoryName.get(id)).filter(Boolean).join(', ')}</Row>
            <Row label={t('wizard.steps.look')} step={3} onEdit={(n) => dispatch({ type: 'goto', step: n })} edit={t('wizard.review.edit')}>{[s.logo, s.cover, ...s.photos].filter(Boolean).length}</Row>
            <Row label={t('wizard.steps.contact')} step={4} onEdit={(n) => dispatch({ type: 'goto', step: n })} edit={t('wizard.review.edit')}>{s.phone}{!s.sameWhatsapp && s.whatsapp ? ` · WhatsApp ${s.whatsapp}` : ''}</Row>
          </dl>
        </section>
      ) : null}

      {error ? <Alert kind="error">{error}</Alert> : null}
      <div className="flex gap-3">
        {s.step > 0 ? <Button type="button" variant="secondary" onClick={() => dispatch({ type: 'goto', step: s.step - 1 })}>{t('wizard.back')}</Button> : null}
        <Button type="submit" loading={busy} disabled={step !== 'review' && !!blocked}>
          {step === 'review' ? t('wizard.publish') : t('wizard.next')}
        </Button>
      </div>
    </form>
  );
}

function Select({ label, value, onChange, options, placeholder, disabled }: { label: string; value: string; onChange: (v: string) => void; options: [string, string][]; placeholder: string; disabled?: boolean }) {
  const id = `sel-${label}`;
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium text-gray-800">{label}</label>
      <select id={id} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3 disabled:bg-gray-100">
        <option value="">{placeholder}</option>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </div>
  );
}

function Row({ label, children, step, onEdit, edit }: { label: string; children: React.ReactNode; step: number; onEdit: (n: number) => void; edit: string }) {
  return (
    <div className="flex items-start justify-between gap-3 p-3">
      <div className="min-w-0"><dt className="text-sm text-gray-600">{label}</dt><dd className="break-words font-medium">{children}</dd></div>
      <button type="button" className="shrink-0 text-sm text-teal-700 underline" onClick={() => onEdit(step)}>{edit}</button>
    </div>
  );
}

function Done({ shop }: { shop: { id: string; slug: string; name: string } }) {
  const t = useTranslations();
  const url = shopUrl(siteUrl(), shop.slug);
  const [copied, setCopied] = useState(false);
  return (
    <section className="space-y-5 text-center">
      <h1 className="text-3xl font-bold text-teal-700">{t('wizard.done.title')}</h1>
      <p className="text-gray-700">{t('wizard.done.subtitle')}</p>
      <p className="break-all rounded-lg bg-gray-50 p-3 font-mono">{url}</p>
      <div className="space-y-3">
        <a href={whatsappShare(t('wizard.done.shareText', { name: shop.name, url }))} rel="noopener" className="flex min-h-12 items-center justify-center rounded-lg bg-leaf-700 font-semibold text-white">{t('wizard.done.whatsapp')}</a>
        <Button variant="secondary" onClick={async () => { await navigator.clipboard?.writeText(url); setCopied(true); }}>{copied ? t('wizard.done.copied') : t('wizard.done.copy')}</Button>
        <Link href={`/${shop.slug}`} className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('wizard.done.view')}</Link>
        <Link href={`/shop/${shop.id}`} className="block text-teal-700 underline">{t('wizard.done.dashboard')}</Link>
      </div>
    </section>
  );
}
