'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { FRESH_CHECKS, LISTING_GRADES, supportedGrade, type DeviceChecks, type ListingGrade } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useRef, useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { useShop } from '@/features/dashboard/shop-shell';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { pickVariant } from '@/lib/format';
import { useDeviceCategories } from './browse';
import { ChecksFields, field, fieldLabel, GradePair, type ShopListing, type T } from './common';

type Body = components['schemas']['ListingIn'];
const digits = (v: string) => v.replace(/\D/g, '');

export function SellDesk({ businessId, device }: { businessId: string; device?: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const shop = useShop(businessId).data;
  const manage = shop?.my_role === 'owner' || shop?.my_role === 'manager';
  const inspector = (manage || shop?.my_role === 'technician') && (shop?.verification_tier === 'verified' || shop?.verification_tier === 'trusted');
  const [editing, setEditing] = useState<ShopListing | 'new' | null>(device ? 'new' : null);
  const key = ['biz', businessId, 'listings'];
  const list = useInfiniteQuery({
    queryKey: [...key, lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/businesses/{business_id}/listings', { params: { path: { business_id: businessId }, query: { lang, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const done = () => { setEditing(null); void qc.invalidateQueries({ queryKey: key }); };
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{t('market.sellTitle')}</h1>
      {editing ? (
        <ListingForm key={editing === 'new' ? 'new' : editing.id} businessId={businessId} listing={editing === 'new' ? null : editing} initialDevice={editing === 'new' ? (device ?? '') : ''} onDone={done} onCancel={() => setEditing(null)} />
      ) : manage ? <Button onClick={() => setEditing('new')}>{t('market.add')}</Button> : null}
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <p className="text-sm text-gray-600">{t('market.noListings')}</p> : null}
      <ul className="space-y-3">
        {items.map((l) => (
          <Row key={l.id} businessId={businessId} listing={l} manage={manage} inspector={!!inspector} onEdit={() => setEditing(l)} onChanged={done} />
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('market.more')}</Button> : null}
    </main>
  );
}

function Row({ businessId, listing: l, manage, inspector, onEdit, onChanged }: {
  businessId: string; listing: ShopListing; manage: boolean; inspector: boolean; onEdit: () => void; onChanged: () => void;
}) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [code, setCode] = useState<string | null>(null);
  const [inspecting, setInspecting] = useState<DeviceChecks | null>(null);
  const path = { business_id: businessId, listing_id: l.id };
  const act = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: onChanged });
  const post = (verb: 'publish' | 'confirm' | 'withdraw') => act.mutate(async () =>
    unwrap(await auth.client.POST(`/v1/businesses/{business_id}/listings/{listing_id}/${verb}`, { params: { path } })));
  const open = l.status === 'draft' || l.status === 'published';
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3">
      <p className="font-semibold">{l.title}</p>
      <p className="text-sm">{money(l.price, l.currency)}, {t(`market.status.${l.status}`)}</p>
      <GradePair listing={l} />
      {l.expired ? <Alert kind="error">{t('market.expired')}</Alert> : null}
      {l.hidden ? <Alert kind="error">{t('market.hidden')}</Alert> : null}
      {l.status === 'sold' && l.device_id ? <Alert kind={l.sale_verified ? 'success' : 'info'}>{t(l.sale_verified ? 'market.verifiedSale' : 'market.awaitingBuyer')}</Alert> : null}
      {code ? <Alert kind="success"><strong>{t('market.handover', { code })}</strong> {t('market.handoverHint')}</Alert> : null}
      <Problem error={act.error} />
      {manage && l.status === 'published' ? <Button onClick={() => post('confirm')}>{t('market.stillThere')}</Button> : null}
      {manage && (l.status === 'draft' || l.status === 'withdrawn') ? <Button onClick={() => post('publish')}>{t('market.publish')}</Button> : null}
      {manage && l.status === 'published' ? (
        <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate(async () => {
          const out = unwrap(await auth.client.POST('/v1/businesses/{business_id}/listings/{listing_id}/sold', { params: { path } }));
          setCode(out.handover_code ?? null);
        })}>{t('market.sold')}</Button>
      ) : null}
      {manage && l.status === 'sold' && l.held_by_me && !l.sale_verified ? (
        <Button variant="secondary" onClick={() => act.mutate(async () => {
          setCode(unwrap(await auth.client.POST('/v1/businesses/{business_id}/listings/{listing_id}/handover-code', { params: { path } })).handover_code);
        })}>{t('market.newCode')}</Button>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {manage && open ? <Button variant="ghost" onClick={onEdit}>{t('market.edit')}</Button> : null}
        {manage && open ? <Button variant="ghost" onClick={() => post('withdraw')}>{t('market.withdraw')}</Button> : null}
        {inspector && open && !inspecting ? <Button variant="ghost" onClick={() => setInspecting({ ...FRESH_CHECKS })}>{t('market.inspect')}</Button> : null}
      </div>
      {inspecting ? (
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); act.mutate(async () => {
          unwrap(await auth.client.POST('/v1/businesses/{business_id}/listings/{listing_id}/inspection', { params: { path }, body: inspecting }));
          setInspecting(null);
        }); }}>
          <ChecksFields value={inspecting} onChange={setInspecting} />
          <Button type="submit" loading={act.isPending}>{t('market.saveInspection')}</Button>
          <Button variant="ghost" onClick={() => setInspecting(null)}>{t('market.cancel')}</Button>
        </form>
      ) : null}
    </li>
  );
}

function ListingForm({ businessId, listing, initialDevice, onDone, onCancel }: { businessId: string; listing: ShopListing | null; initialDevice: string; onDone: () => void; onCancel: () => void }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const categories = useDeviceCategories();
  const [device, setDevice] = useState(listing?.device_id ?? initialDevice);
  const [category, setCategory] = useState(listing?.category_id ?? '');
  const [title, setTitle] = useState(listing?.title ?? '');
  const [price, setPrice] = useState(listing ? String(listing.price) : '');
  const [warranty, setWarranty] = useState(listing ? String(listing.warranty_days) : '0');
  const [checks, setChecks] = useState<DeviceChecks>((listing?.declared.checks as DeviceChecks | undefined) ?? { ...FRESH_CHECKS });
  const [chosen, setGrade] = useState<ListingGrade | null>(listing?.declared.grade ?? null);
  const [defects, setDefects] = useState(listing?.defects ?? '');
  const [parts, setParts] = useState(listing?.parts_replaced ?? '');
  const [about, setAbout] = useState(listing?.description ?? '');
  const [photos, setPhotos] = useState<Photo[]>(listing?.photos.map((p) => ({ id: p.id, previewUrl: pickVariant(p.variants, ['w480'])?.url ?? '' })) ?? []);
  const intent = useRef({ for: '', key: '' });
  const [model, setModel] = useState(listing?.device_model_id ?? '');
  const mine = useQuery({ queryKey: ['me', 'devices'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/devices', { params: { query: {} } })) });
  const best = supportedGrade(checks);
  // Never claim more than the answers support; a seller may still choose to claim less.
  const grade = chosen && chosen >= best ? chosen : best;
  const linked = mine.data?.items.find((d) => d.id === device);
  const categoryId = linked?.category_id ?? category;
  const models = useQuery({
    queryKey: ['device-models', categoryId], enabled: !!categoryId && !device,
    queryFn: async () => unwrap(await auth.client.GET('/v1/device-models', { params: { query: { category_id: categoryId } } })),
  });
  const save = useMutation({
    mutationFn: async () => {
      const body: Body = {
        category_id: categoryId, title, price: Number(price), declared_grade: grade, checks,
        defects, parts_replaced: parts, description: about, warranty_days: Number(warranty || 0),
        device_id: device || null, device_model_id: model || null, photo_ids: photos.map((p) => p.id),
      };
      if (listing) return unwrap(await auth.client.PUT('/v1/businesses/{business_id}/listings/{listing_id}', { params: { path: { business_id: businessId, listing_id: listing.id } }, body }));
      const what = JSON.stringify(body);
      if (intent.current.for !== what) intent.current = { for: what, key: crypto.randomUUID() };
      return unwrap(await auth.client.POST('/v1/businesses/{business_id}/listings', { params: { path: { business_id: businessId }, header: { 'Idempotency-Key': intent.current.key } }, body }));
    },
    onSuccess: onDone,
  });
  // A colleague's linked device is not in my list: keep the link rather than silently drop it.
  const foreign = listing?.device_id && !mine.data?.items.some((d) => d.id === listing.device_id) ? listing.device_id : null;
  return (
    <form className="space-y-3" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }}>
      <label className={fieldLabel}>{t('market.passportDevice')}
        <select className={field} value={device} onChange={(e) => setDevice(e.target.value)}>
          <option value="">{t('market.noPassport')}</option>
          {foreign ? <option value={foreign}>{listing?.title}</option> : null}
          {mine.data?.items.map((d) => <option key={d.id} value={d.id}>{[d.brand, d.model_name].filter(Boolean).join(' ') || d.category} ({d.public_code})</option>)}
        </select>
      </label>
      <p className="text-sm text-gray-600">{t('market.passportHint')}</p>
      {!linked ? (
        <label className={fieldLabel}>{t('market.category')}
          <select className={field} required value={category} onChange={(e) => { setCategory(e.target.value); setModel(''); }}>
            <option value="">—</option>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
      ) : null}
      {!device && models.data?.length ? (
        <label className={fieldLabel}>{t('market.model')}
          <select className={field} value={model} onChange={(e) => setModel(e.target.value)}>
            <option value="">{t('market.otherModel')}</option>
            {models.data.map((m) => <option key={m.id} value={m.id}>{m.brand} {m.name}</option>)}
          </select>
        </label>
      ) : null}
      <label className={fieldLabel}>{t('market.name')}<input className={field} required minLength={5} maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label className={fieldLabel}>{t('market.price')}<input className={field} required inputMode="numeric" value={price} onChange={(e) => setPrice(digits(e.target.value))} /></label>
      <label className={fieldLabel}>{t('market.warrantyDays')}<input className={field} inputMode="numeric" value={warranty} onChange={(e) => setWarranty(digits(e.target.value))} /></label>
      <ChecksFields value={checks} onChange={setChecks} />
      <label className={fieldLabel}>{t('market.yourGrade')}
        <select className={field} value={grade} onChange={(e) => setGrade(e.target.value as ListingGrade)}>
          {LISTING_GRADES.filter((g) => g >= best).map((g) => <option key={g} value={g}>{g.toUpperCase()}: {t(`market.grade.${g}`)}</option>)}
        </select>
      </label>
      <p className="text-sm text-gray-600">{t('market.supports', { grade: best.toUpperCase() })}</p>
      <label className={fieldLabel}>{t('market.defects')}<textarea className={`${field} py-2`} rows={2} maxLength={300} required={grade === 'd'} value={defects} onChange={(e) => setDefects(e.target.value)} /></label>
      <label className={fieldLabel}>{t('market.partsReplaced')}<input className={field} maxLength={300} value={parts} onChange={(e) => setParts(e.target.value)} /></label>
      <label className={fieldLabel}>{t('market.about')}<textarea className={`${field} py-2`} rows={3} maxLength={1000} value={about} onChange={(e) => setAbout(e.target.value)} /></label>
      <MultiPhoto auth={auth} purpose="listing_photo" value={photos} onChange={setPhotos} max={8} label={t('market.photos')} hint={t('market.photoHint')} />
      <Problem error={save.error} />
      <Button type="submit" loading={save.isPending} disabled={!categoryId || !price || title.trim().length < 5}>{listing ? t('market.saveChanges') : t('market.save')}</Button>
      <Button variant="ghost" onClick={onCancel}>{t('market.cancel')}</Button>
    </form>
  );
}
