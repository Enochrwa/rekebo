'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { parsePriceList, type PartGradeCode } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useRef, useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useShop } from '@/features/dashboard/shop-shell';
import { money } from '@/features/quotes/lib';
import { CategorySelect, Confirmed, GradeSelect, input, label, ModelPicker, Problem, type Model } from './common';

type Supplier = components['schemas']['SupplierOut'];
type Part = components['schemas']['PartOut'];
type PartBody = components['schemas']['PartIn'];

/** One key per thing being sent: a retry after a dropped connection must not add it twice. */
function useIntentKey() {
  const intent = useRef({ for: '', key: '' });
  return (what: string) => {
    if (intent.current.for !== what) intent.current = { for: what, key: crypto.randomUUID() };
    return intent.current.key;
  };
}

export function SupplierDesk({ businessId }: { businessId: string }) {
  const tt = useTranslations('parts');
  const auth = useAuthManager();
  const role = useShop(businessId).data?.my_role;
  const profile = useQuery({
    queryKey: ['biz', businessId, 'supplier'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/supplier', { params: { path: { business_id: businessId } } })),
  });
  const status = profile.data?.status;
  const listing = status === 'pending' || status === 'approved' || status === 'suspended';
  return (
    <main className="mx-auto max-w-md space-y-5 p-6 pb-16">
      <h1 className="text-2xl font-bold">{tt('supplierTitle')}</h1>
      <p className="text-sm text-gray-600">{tt('supplierIntro')}</p>
      <Problem error={profile.error} />
      {profile.data ? <Application businessId={businessId} current={profile.data} owner={role === 'owner'} /> : null}
      {listing ? <PartsList businessId={businessId} /> : null}
      {status === 'approved' ? <Demand businessId={businessId} /> : null}
    </main>
  );
}

function Application({ businessId, current, owner }: { businessId: string; current: Supplier; owner: boolean }) {
  const tt = useTranslations('parts');
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [about, setAbout] = useState(current.about ?? '');
  const [delivers, setDelivers] = useState(current.delivers ?? false);
  const [note, setNote] = useState(current.delivery_note ?? '');
  const save = useMutation({
    mutationFn: async () => unwrap(await auth.client.PUT('/v1/businesses/{business_id}/supplier', { params: { path: { business_id: businessId } }, body: { about, delivers, delivery_note: note } })),
    onSuccess: (data) => qc.setQueryData(['biz', businessId, 'supplier'], data),
  });
  const status = current.status;
  return (
    <section className="space-y-3">
      {status !== 'none' ? (
        <Alert kind={status === 'approved' ? 'success' : status === 'pending' ? 'info' : 'error'}>
          {tt(`status.${status}`)}{current.reason ? ` ${tt(`reason.${current.reason}` as never)}` : ''}
        </Alert>
      ) : null}
      {owner ? (
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <label className={label}>{tt('about')}<textarea className={`${input} py-2`} rows={3} minLength={10} maxLength={300} required value={about} onChange={(e) => setAbout(e.target.value)} /></label>
          <Checkbox label={tt('iDeliver')} checked={delivers} onChange={(e) => setDelivers(e.target.checked)} />
          <label className={label}>{tt('deliveryNote')}<input className={input} maxLength={160} value={note} onChange={(e) => setNote(e.target.value)} /></label>
          <Problem error={save.error} />
          <Button type="submit" loading={save.isPending} disabled={about.trim().length < 10}>{status === 'none' || status === 'rejected' ? tt('apply') : tt('saveDetails')}</Button>
        </form>
      ) : status === 'none' ? <p className="text-sm">{tt('ownerOnly')}</p> : null}
    </section>
  );
}

function PartsList({ businessId }: { businessId: string }) {
  const tt = useTranslations('parts');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const lang = useLocale() as 'en';
  const [stale, setStale] = useState(false);
  const [editing, setEditing] = useState<Part | 'new' | null>(null);
  const key = ['biz', businessId, 'parts'];
  const path = { business_id: businessId };
  const list = useInfiniteQuery({
    queryKey: [...key, stale, lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/businesses/{business_id}/parts', { params: { path, query: { stale, lang, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const act = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: refresh });
  const all = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/parts/confirm-all', { params: { path } })),
    onSuccess: refresh,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <section className="space-y-3" aria-labelledby="list-h">
      <h2 id="list-h" className="text-lg font-semibold">{tt('listTitle')}</h2>
      {editing ? (
        <PartForm key={editing === 'new' ? 'new' : editing.id} businessId={businessId} part={editing === 'new' ? null : editing} onDone={() => { setEditing(null); void refresh(); }} onCancel={() => setEditing(null)} />
      ) : (
        <Button onClick={() => setEditing('new')}>{tt('addPart')}</Button>
      )}
      <Button variant="secondary" loading={all.isPending} disabled={items.length === 0} onClick={() => all.mutate()}>{tt('confirmAll')}</Button>
      {all.data ? <Alert kind="success">{tt('confirmedAll', { count: all.data.confirmed })}</Alert> : null}
      <Checkbox label={tt('staleOnly')} checked={stale} onChange={(e) => setStale(e.target.checked)} />
      <Problem error={list.error ?? act.error ?? all.error} />
      {list.isSuccess && items.length === 0 ? <p className="text-sm text-gray-600">{tt('emptyList')}</p> : null}
      <ul className="space-y-3">
        {items.map((p) => (
          <li key={p.id} className="space-y-2 rounded-lg border border-gray-200 p-3">
            <p className="font-semibold">{p.title} · {money(p.price, p.currency)}</p>
            <p className="text-sm">{p.category_name} · {p.stock_qty > 0 ? tt('inStock', { count: p.stock_qty }) : tt('outOfStock')}{p.sku ? ` · ${p.sku}` : ''}</p>
            <p className={`text-sm ${p.freshness === 'stale' ? 'text-danger' : 'text-gray-600'}`}><Confirmed at={p.last_confirmed_at} /> · {tr(`freshness.short.${p.freshness}`)}</p>
            {p.models.length ? <p className="text-sm text-gray-600">{tt('fits', { models: p.models.map((m) => m.name).join(', ') })}</p> : null}
            {p.reports.length ? <Alert kind="error">{tt('reports', { reasons: p.reports.map((r) => tt(`report.${r}`)).join(', ') })}</Alert> : null}
            <Button onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/parts/{part_id}/confirm', { params: { path: { ...path, part_id: p.id } }, body: {} })))}>{tt('confirm')}</Button>
            <div className="flex gap-2">
              <Button variant="ghost" onClick={() => setEditing(p)}>{tt('edit')}</Button>
              <Button variant="ghost" onClick={() => act.mutate(async () => unwrap(await auth.client.DELETE('/v1/businesses/{business_id}/parts/{part_id}', { params: { path: { ...path, part_id: p.id } } })))}>{tt('archive')}</Button>
            </div>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{tr('requests.loadMore')}</Button> : null}
      <Import businessId={businessId} onDone={refresh} />
    </section>
  );
}

function PartForm({ businessId, part, onDone, onCancel }: { businessId: string; part: Part | null; onDone: () => void; onCancel: () => void }) {
  const tt = useTranslations('parts');
  const auth = useAuthManager();
  const keyFor = useIntentKey();
  const [category, setCategory] = useState(part?.category_id ?? '');
  const [title, setTitle] = useState(part?.title ?? '');
  const [brand, setBrand] = useState(part?.brand ?? '');
  const [sku, setSku] = useState(part?.sku ?? '');
  const [grade, setGrade] = useState<PartGradeCode | ''>(part?.part_grade ?? 'oem');
  const [price, setPrice] = useState(part ? String(part.price) : '');
  const [stock, setStock] = useState(part ? String(part.stock_qty) : '1');
  const [warranty, setWarranty] = useState(part ? String(part.warranty_days) : '0');
  const [models, setModels] = useState<Model[]>(part?.models ?? []);
  const number = (v: string) => v.replace(/\D/g, '');
  const save = useMutation({
    mutationFn: async () => {
      const body: PartBody = { category_id: category, title, brand: brand || null, sku: sku || null, part_grade: grade || 'oem', price: Number(price), stock_qty: Number(stock || 0), warranty_days: Number(warranty || 0), model_ids: models.map((m) => m.id) };
      const path = { business_id: businessId };
      if (part) return unwrap(await auth.client.PUT('/v1/businesses/{business_id}/parts/{part_id}', { params: { path: { ...path, part_id: part.id } }, body }));
      return unwrap(await auth.client.POST('/v1/businesses/{business_id}/parts', { params: { path, header: { 'Idempotency-Key': keyFor(JSON.stringify(body)) } }, body }));
    },
    onSuccess: onDone,
  });
  const ready = category && title.trim().length >= 3 && Number(price) > 0;
  return (
    <form className="space-y-3 rounded-lg border border-teal-600 p-3" aria-label={part ? tt('editPart') : tt('addPart')} onSubmit={(e: FormEvent) => { e.preventDefault(); if (ready) save.mutate(); }}>
      <CategorySelect value={category} onChange={setCategory} />
      <label className={label}>{tt('name')}<input className={input} value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} /></label>
      <ModelPicker chosen={models} onChange={setModels} />
      <GradeSelect value={grade} onChange={setGrade} />
      <label className={label}>{tt('price')}<input className={input} inputMode="numeric" value={price} onChange={(e) => setPrice(number(e.target.value))} /></label>
      <label className={label}>{tt('stock')}<input className={input} inputMode="numeric" value={stock} onChange={(e) => setStock(number(e.target.value))} /></label>
      <label className={label}>{tt('warrantyDays')}<input className={input} inputMode="numeric" value={warranty} onChange={(e) => setWarranty(number(e.target.value))} /></label>
      <label className={label}>{tt('brand')}<input className={input} value={brand} maxLength={60} onChange={(e) => setBrand(e.target.value)} /></label>
      <label className={label}>{tt('sku')}<input className={input} value={sku} maxLength={40} onChange={(e) => setSku(e.target.value)} /></label>
      <Problem error={save.error} />
      <Button type="submit" loading={save.isPending} disabled={!ready}>{tt('save')}</Button>
      <Button variant="ghost" type="button" onClick={onCancel}>{tt('cancel')}</Button>
    </form>
  );
}

function Import({ businessId, onDone }: { businessId: string; onDone: () => void }) {
  const tt = useTranslations('parts');
  const auth = useAuthManager();
  const keyFor = useIntentKey();
  const [category, setCategory] = useState('');
  const [grade, setGrade] = useState<PartGradeCode | ''>('oem');
  const [models, setModels] = useState<Model[]>([]);
  const [text, setText] = useState('');
  const parsed = parsePriceList(text, grade || 'oem');
  const run = useMutation({
    mutationFn: async () => {
      const rows = parsed.rows.map((r) => ({ ...r, category_id: category, warranty_days: 0, model_ids: models.map((m) => m.id) }));
      return unwrap(await auth.client.POST('/v1/businesses/{business_id}/parts/import', { params: { path: { business_id: businessId }, header: { 'Idempotency-Key': keyFor(JSON.stringify(rows)) } }, body: { rows } }));
    },
    onSuccess: () => { setText(''); onDone(); },
  });
  const ready = category && parsed.rows.length > 0 && parsed.errors.length === 0;
  return (
    <details className="space-y-3 rounded-lg bg-gray-50 p-3">
      <summary className="min-h-12 cursor-pointer content-center font-semibold">{tt('importTitle')}</summary>
      <p className="text-sm text-gray-600">{tt('importHelp')}</p>
      <CategorySelect value={category} onChange={setCategory} />
      <GradeSelect value={grade} onChange={setGrade} />
      <ModelPicker chosen={models} onChange={setModels} />
      <label className={label}>{tt('importText')}<textarea className={`${input} py-2 font-mono text-sm`} rows={6} value={text} onChange={(e) => { setText(e.target.value); run.reset(); }} /></label>
      {parsed.errors.slice(0, 5).map((e) => <Alert key={`${e.line}`} kind="error">{tt('importLine', { line: e.line, problem: tt(`importProblem.${e.problem}`) })}</Alert>)}
      {parsed.rows.length ? <p className="text-sm">{tt('importReady', { count: parsed.rows.length })}</p> : null}
      <Problem error={run.error} />
      {run.data ? <Alert kind="success">{tt('imported', { created: run.data.created, updated: run.data.updated })}</Alert> : null}
      <Button disabled={!ready} loading={run.isPending} onClick={() => run.mutate()}>{tt('importRun')}</Button>
    </details>
  );
}

function Demand({ businessId }: { businessId: string }) {
  const tt = useTranslations('parts');
  const auth = useAuthManager();
  const lang = useLocale() as 'en';
  const demand = useQuery({
    queryKey: ['biz', businessId, 'parts-demand', lang],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/parts-demand', { params: { path: { business_id: businessId }, query: { lang } } })),
  });
  return (
    <section className="space-y-2" aria-labelledby="demand-h">
      <h2 id="demand-h" className="text-lg font-semibold">{tt('demandTitle')}</h2>
      <p className="text-sm text-gray-600">{tt('demandIntro')}</p>
      {demand.data?.length === 0 ? <p className="text-sm">{tt('demandNone')}</p> : null}
      <ul className="space-y-1">
        {demand.data?.map((d) => (
          <li key={`${d.model.id}:${d.category_id}`} className="flex justify-between gap-2 text-sm">
            <span>{d.model.name} · {d.category_name ?? tt('anyCategory')}</span>
            <span className="shrink-0 font-semibold">{tt('demandShops', { count: d.shops })}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
