'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import QRCode from 'qrcode';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useId, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { ValueTracker } from '@/features/tradein/value';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useCategories } from '@/features/common/categories';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { whatsappShare } from '@/features/shop/share';
import {
  ACQUIRED, BATTERY_STATES, DISPOSE_REASONS, SCOPES, SCREEN_STATES, deviceName, dayLabel, emptyRegisterForm, healthBody, identifierLines, passportShareText, registerBody, uploadReceipt,
  type Device, type RegisterForm, type Scope, type T,
} from './lib';
import { ChainBadge, Timeline } from './timeline';
import { GuidedCheck, ImpactCard, KnowMyDevice, Reminders } from '@/features/care/care';

const select = 'min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3 text-base';

function useT(): T { return useTranslations() as unknown as T; }
function useProblem(...errors: unknown[]) {
  const t = useTranslations();
  const e = errors.find(Boolean);
  return e ? <Alert kind="error">{t(problemRef(e).key as never)}</Alert> : null;
}

export function QrImage({ url, label }: { url: string; label: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    void QRCode.toDataURL(url, { margin: 2, width: 240, errorCorrectionLevel: 'M' }).then((s) => { if (alive) setSrc(s); });
    return () => { alive = false; };
  }, [url]);
  return src ? <img src={src} alt={label} width={240} height={240} className="mx-auto" /> : null;
}

/** "My devices": every Passport the signed-in person owns. */
export function MyDevices() {
  const t = useT();
  const auth = useAuthManager();
  const list = useInfiniteQuery({
    queryKey: ['me', 'devices'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/me/devices', { params: { query: { ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{t('passport.title')}</h1>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Link href="/me/devices/new" className="inline-flex min-h-12 items-center justify-center rounded-lg bg-teal-600 px-4 font-semibold text-white">{t('passport.register')}</Link>
        <Link href="/me/devices/accept" className="inline-flex min-h-12 items-center justify-center rounded-lg border border-gray-300 px-4 font-semibold">{t('passport.receive')}</Link>
      </div>
      {list.isSuccess && items.length === 0 ? <p className="text-gray-600">{t('passport.empty')}</p> : null}
      <ul className="space-y-2">
        {items.map((d) => (
          <li key={d.id}>
            <Link href={`/me/devices/${d.id}`} className="block space-y-1 rounded-lg border border-gray-200 p-3">
              <span className="block font-semibold">{deviceName(d)}</span>
              <span className="block text-sm text-gray-600">{[d.category, ...identifierLines(d, t)].join(' · ')}</span>
              <span className="block text-xs text-gray-600">{t(`passport.status.${d.status}`)}{d.provisional ? ` · ${t('passport.provisional')}` : ''}</span>
            </Link>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('passport.title')} +</Button> : null}
      <Reminders />
      <ImpactCard />
      <Link href="/devices" className="inline-flex min-h-12 items-center font-semibold text-teal-800 underline">{t('care.catalogue.title')}</Link>
    </main>
  );
}

function ReceiptPicker({ value, onChange }: { value: string | null; onChange: (id: string | null) => void }) {
  const t = useT();
  const auth = useAuthManager();
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  async function pick(file: File | undefined) {
    if (!file) return;
    setBusy(true); setFailed(false);
    try { onChange(await uploadReceipt(auth, file)); } catch { setFailed(true); } finally { setBusy(false); }
  }
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium text-gray-800">{t('passport.form.receipt')}</p>
      <p className="text-sm text-gray-600">{t('passport.form.receiptHint')}</p>
      <div className="flex items-center gap-3">
        <label htmlFor={id} className={`inline-flex min-h-12 cursor-pointer items-center rounded-lg border border-gray-300 bg-white px-4 text-sm font-semibold ${busy ? 'pointer-events-none opacity-50' : ''}`}>
          {busy ? t('passport.form.receiptUploading') : value ? '✓' : t('photos.add')}
        </label>
        <input id={id} type="file" accept="image/*" capture="environment" className="sr-only" disabled={busy} onChange={(e) => { void pick(e.target.files?.[0]); e.target.value = ''; }} />
        {value && !busy ? <button type="button" className="min-h-12 px-2 text-sm text-danger underline" onClick={() => onChange(null)}>{t('passport.form.receiptRemove')}</button> : null}
      </div>
      {failed ? <Alert kind="error">{t('passport.form.receiptFailed')}</Alert> : null}
    </div>
  );
}

function HealthFields({ f, set, t }: { f: Pick<RegisterForm, 'powers_on' | 'screen' | 'battery' | 'battery_pct' | 'storage_total' | 'storage_free'>; set: (p: Partial<RegisterForm>) => void; t: T }) {
  return (
    <fieldset className="space-y-3">
      <label className="flex min-h-12 items-center gap-3 text-base">
        <input type="checkbox" className="size-5" checked={f.powers_on === true} onChange={(e) => set({ powers_on: e.target.checked })} />
        {t('passport.form.poweredOn')}
      </label>
      <label className="block space-y-1 text-sm font-medium text-gray-800">{t('passport.form.screen')}
        <select className={select} value={f.screen} onChange={(e) => set({ screen: e.target.value })}>
          <option value="" />{SCREEN_STATES.map((s) => <option key={s} value={s}>{t(`passport.form.screenState.${s}`)}</option>)}
        </select>
      </label>
      <label className="block space-y-1 text-sm font-medium text-gray-800">{t('passport.form.battery')}
        <select className={select} value={f.battery} onChange={(e) => set({ battery: e.target.value })}>
          <option value="" />{BATTERY_STATES.map((s) => <option key={s} value={s}>{t(`passport.form.batteryState.${s}`)}</option>)}
        </select>
      </label>
      <Field label={t('passport.form.batteryPct')} inputMode="numeric" value={f.battery_pct} onChange={(e) => set({ battery_pct: e.target.value })} />
      <Field label={t('passport.form.storageTotal')} inputMode="numeric" value={f.storage_total} onChange={(e) => set({ storage_total: e.target.value })} />
      <Field label={t('passport.form.storageFree')} inputMode="numeric" value={f.storage_free} onChange={(e) => set({ storage_free: e.target.value })} />
    </fieldset>
  );
}

/** Register a device: kind, a few identifying facts, the receipt photo and guided condition questions. */
export function RegisterDevice() {
  const t = useT();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const cats = useCategories();
  const [f, setF] = useState<RegisterForm>(emptyRegisterForm);
  const set = (p: Partial<RegisterForm>) => setF((x) => ({ ...x, ...p }));
  const [key] = useState(() => crypto.randomUUID());
  const models = useQuery({
    queryKey: ['device-models', f.category_id, f.brand],
    enabled: f.category_id !== '' && f.brand.trim().length >= 2,
    queryFn: async () => unwrap(await auth.client.GET('/v1/device-models', { params: { query: { q: f.brand.trim(), category_id: f.category_id } } })),
  });
  const create = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/devices', { params: { header: { 'Idempotency-Key': key } }, body: registerBody(f) })),
    onSuccess: (d) => { void qc.invalidateQueries({ queryKey: ['me', 'devices'] }); router.replace(`/me/devices/${d.id}`); },
  });
  const problem = useProblem(create.error);
  return (
    <main className="mx-auto max-w-md space-y-5 p-6 pb-16">
      <h1 className="text-2xl font-bold">{t('passport.form.title')}</h1>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
        <label className="block space-y-1 text-sm font-medium text-gray-800">{t('passport.form.kind')}
          <select className={select} required value={f.category_id} onChange={(e) => set({ category_id: e.target.value })}>
            <option value="">{t('passport.form.pickKind')}</option>
            {(cats.data ?? []).filter((c) => c.leaf && c.kind === 'device').map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <Field label={t('passport.form.brand')} value={f.brand} maxLength={40} onChange={(e) => set({ brand: e.target.value })} list="device-brands" />
        <Field label={t('passport.form.modelName')} value={f.model_name} maxLength={60} onChange={(e) => set({ model_name: e.target.value })} list="device-model-names" />
        <datalist id="device-model-names">{(models.data ?? []).map((m) => <option key={m.id} value={m.name} />)}</datalist>
        <Field label={t('passport.form.nickname')} value={f.nickname} maxLength={40} onChange={(e) => set({ nickname: e.target.value })} />
        <Field label={t('passport.form.imei')} hint={t('passport.form.imeiHint')} inputMode="numeric" autoComplete="off" value={f.imei} maxLength={24} onChange={(e) => set({ imei: e.target.value })} />
        <Field label={t('passport.form.serial')} autoComplete="off" value={f.serial} maxLength={40} onChange={(e) => set({ serial: e.target.value })} />
        <Field label={t('passport.form.acquiredOn')} type="date" max={new Date().toISOString().slice(0, 10)} value={f.acquired_on} onChange={(e) => set({ acquired_on: e.target.value })} />
        <label className="block space-y-1 text-sm font-medium text-gray-800">{t('passport.form.acquiredFrom')}
          <select className={select} value={f.acquired_from} onChange={(e) => set({ acquired_from: e.target.value as RegisterForm['acquired_from'] })}>
            <option value="" />{ACQUIRED.map((a) => <option key={a} value={a}>{t(`passport.form.acquired.${a}`)}</option>)}
          </select>
        </label>
        <Field label={t('passport.form.price')} inputMode="numeric" value={f.price} onChange={(e) => set({ price: e.target.value })} />
        <ReceiptPicker value={f.receipt} onChange={(receipt) => set({ receipt })} />
        <h2 className="pt-2 text-lg font-semibold">{t('passport.form.healthTitle')}</h2>
        <p className="text-sm text-gray-600">{t('passport.form.healthHint')}</p>
        <HealthFields f={f} set={set} t={t} />
        {problem}
        <Button type="submit" loading={create.isPending} disabled={!f.category_id}>{t('passport.form.submit')}</Button>
      </form>
    </main>
  );
}

/** Enter a transfer code to take over a device. */
export function AcceptTransfer() {
  const t = useT();
  const auth = useAuthManager();
  const router = useRouter();
  const [code, setCode] = useState('');
  const accept = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/devices/transfers/accept', { body: { code: code.trim() } })),
    onSuccess: (d) => router.replace(`/me/devices/${d.id}`),
  });
  const problem = useProblem(accept.error);
  return (
    <main className="mx-auto max-w-md space-y-4 p-6">
      <h1 className="text-2xl font-bold">{t('passport.accept.title')}</h1>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); accept.mutate(); }}>
        <Field label={t('passport.accept.code')} hint={t('passport.accept.hint')} value={code} autoCapitalize="characters" autoComplete="off" maxLength={24} onChange={(e) => setCode(e.target.value)} />
        {problem}
        <Button type="submit" loading={accept.isPending} disabled={code.trim().length < 8}>{t('passport.accept.submit')}</Button>
      </form>
    </main>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="space-y-3 border-t border-gray-200 pt-4"><h2 className="text-lg font-semibold">{title}</h2>{children}</section>;
}

function HealthSection({ id }: { id: string }) {
  const t = useT();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [f, setF] = useState(emptyRegisterForm);
  const set = (p: Partial<RegisterForm>) => setF((x) => ({ ...x, ...p }));
  const save = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/devices/{device_id}/health', { params: { path: { device_id: id } }, body: healthBody(f) ?? {} })),
    onSuccess: (d) => { qc.setQueryData(['me', 'device', id], d); setF(emptyRegisterForm()); },
  });
  const problem = useProblem(save.error);
  return (
    <Section title={t('passport.health.title')}>
      <p className="text-sm text-gray-600">{t('passport.form.healthHint')}</p>
      <HealthFields f={f} set={set} t={t} />
      {problem}
      <Button variant="secondary" loading={save.isPending} disabled={healthBody(f) === null} onClick={() => save.mutate()}>{t('passport.health.submit')}</Button>
    </Section>
  );
}

function NotesSection({ d }: { d: Device }) {
  const t = useT();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [body, setBody] = useState('');
  const refresh = () => qc.invalidateQueries({ queryKey: ['me', 'device', d.id] });
  const add = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/devices/{device_id}/notes', { params: { path: { device_id: d.id } }, body: { body: body.trim() } })),
    onSuccess: () => { void refresh(); setBody(''); },
  });
  const del = useMutation({
    mutationFn: async (noteId: string) => { unwrap(await auth.client.DELETE('/v1/me/devices/{device_id}/notes/{note_id}', { params: { path: { device_id: d.id, note_id: noteId } } })); },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['me', 'device', d.id] }),
  });
  const problem = useProblem(add.error, del.error);
  return (
    <Section title={t('passport.notes.title')}>
      <p className="text-sm text-gray-600">{t('passport.notes.help')}</p>
      <ul className="space-y-2">
        {d.notes.map((n) => (
          <li key={n.id} className="flex items-start justify-between gap-2 rounded-lg bg-gray-50 p-3">
            <span className="text-sm">{n.body}</span>
            <button type="button" className="min-h-12 shrink-0 px-2 text-sm text-danger underline" onClick={() => del.mutate(n.id)}>{t('passport.notes.delete')}</button>
          </li>
        ))}
      </ul>
      <textarea aria-label={t('passport.notes.title')} className="min-h-24 w-full rounded-lg border border-gray-300 p-3" maxLength={500} placeholder={t('passport.notes.placeholder')} value={body} onChange={(e) => setBody(e.target.value)} />
      {problem}
      <Button variant="secondary" loading={add.isPending} disabled={!body.trim()} onClick={() => add.mutate()}>{t('passport.notes.add')}</Button>
    </Section>
  );
}

function ShareSection({ d }: { d: Device }) {
  const t = useT();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [scope, setScope] = useState<Scope[]>(['identity', 'history']);
  const [includeValue, setIncludeValue] = useState(false);
  const [days, setDays] = useState('7');
  const [shop, setShop] = useState('');
  const [fresh, setFresh] = useState<string | null>(null);
  const list = useQuery({ queryKey: ['me', 'device', d.id, 'shares'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/devices/{device_id}/share-grants', { params: { path: { device_id: d.id } } })) });
  const create = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/devices/{device_id}/share-grants', { params: { path: { device_id: d.id } }, body: { scope, include_value: includeValue, days: Number(days) || 7, ...(shop.trim() ? { business_slug: shop.trim().replace(/^\/+/, '') } : {}) } })),
    onSuccess: (g) => { setFresh(g.url ?? null); void qc.invalidateQueries({ queryKey: ['me', 'device', d.id, 'shares'] }); },
  });
  const revoke = useMutation({
    mutationFn: async (gid: string) => { unwrap(await auth.client.DELETE('/v1/me/devices/{device_id}/share-grants/{grant_id}', { params: { path: { device_id: d.id, grant_id: gid } } })); },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['me', 'device', d.id, 'shares'] }),
  });
  const problem = useProblem(create.error, revoke.error);
  const toggle = (s: Scope) => setScope((cur) => (cur.includes(s) ? cur.filter((x) => x !== s) : [...cur, s]));
  return (
    <Section title={t('passport.share.title')}>
      <p className="text-sm text-gray-600">{t('passport.share.help')}</p>
      <fieldset className="space-y-1"><legend className="text-sm font-medium">{t('passport.share.scope')}</legend>
        {SCOPES.map((s) => (
          <label key={s} className="flex min-h-12 items-center gap-3"><input type="checkbox" className="size-5" checked={scope.includes(s)} onChange={() => toggle(s)} />{t(`passport.share.scopes.${s}`)}</label>
        ))}
          <label className="flex min-h-12 items-center gap-3"><input type="checkbox" className="size-5" checked={includeValue} onChange={(e) => setIncludeValue(e.target.checked)} />{t('passport.share.scopes.value')}</label>
      </fieldset>
      <Field label={t('passport.share.days')} inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} />
      <Field label={t('passport.share.shopSlug')} value={shop} onChange={(e) => setShop(e.target.value)} />
      {problem}
      <Button loading={create.isPending} disabled={scope.length === 0} onClick={() => create.mutate()}>{shop.trim() ? t('passport.share.shop') : t('passport.share.link')}</Button>
      {fresh ? (
        <div role="status" className="space-y-2 rounded-lg bg-teal-50 p-3">
          <p className="text-sm font-medium">{t('passport.share.linkReady')}</p>
          <p className="break-all text-sm">{fresh}</p>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => void navigator.clipboard?.writeText(fresh)}>{t('passport.detail.copy')}</Button>
            <a className="inline-flex min-h-12 w-full items-center justify-center rounded-lg border border-gray-300 px-4 font-semibold" href={whatsappShare(passportShareText(deviceName(d), fresh))} target="_blank" rel="noreferrer">WhatsApp</a>
          </div>
        </div>
      ) : null}
      {list.isSuccess && list.data.length === 0 ? <p className="text-sm text-gray-600">{t('passport.share.none')}</p> : null}
      <ul className="space-y-2">
        {(list.data ?? []).map((g) => (
          <li key={g.id} className="space-y-1 rounded-lg border border-gray-200 p-3 text-sm">
            <p className="font-semibold">{g.shop ? t('passport.share.toShop', { shop: g.shop.name }) : t('passport.share.anyone')}</p>
            <p>{[...g.scope, ...(g.value_included ? (['value'] as const) : [])].map((s) => t(`passport.share.scopes.${s}`)).join(' · ')}</p>
            <p className="text-gray-600">{g.active ? t('passport.share.active', { date: dayLabel(g.expires_at) }) : t('passport.share.ended')}{g.last_viewed_at ? ` · ${t('passport.share.viewed', { date: dayLabel(g.last_viewed_at) })}` : ''}</p>
            {g.active ? <button type="button" className="min-h-12 text-danger underline" onClick={() => revoke.mutate(g.id)}>{t('passport.share.revoke')}</button> : null}
          </li>
        ))}
      </ul>
    </Section>
  );
}

function TransferSection({ d }: { d: Device }) {
  const t = useT();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [code, setCode] = useState<{ code: string; expires_at: string } | null>(null);
  const start = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/devices/{device_id}/transfer', { params: { path: { device_id: d.id } } })),
    onSuccess: (c) => { setCode(c); void qc.invalidateQueries({ queryKey: ['me', 'device', d.id] }); },
  });
  const cancel = useMutation({
    mutationFn: async () => { unwrap(await auth.client.DELETE('/v1/me/devices/{device_id}/transfer', { params: { path: { device_id: d.id } } })); },
    onSuccess: () => { setCode(null); void qc.invalidateQueries({ queryKey: ['me', 'device', d.id] }); },
  });
  const problem = useProblem(start.error, cancel.error);
  return (
    <Section title={t('passport.transfer.title')}>
      <p className="text-sm text-gray-600">{t('passport.transfer.help')}</p>
      {code ? (
        <div role="status" className="space-y-1 rounded-lg bg-teal-50 p-3">
          <p className="text-sm">{t('passport.transfer.code')}</p>
          <p className="text-2xl font-bold tracking-widest" data-testid="transfer-code">{code.code}</p>
          <p className="text-sm text-gray-600">{t('passport.transfer.valid', { date: dayLabel(code.expires_at) })}</p>
        </div>
      ) : d.transfer_expires_at ? <p className="text-sm">{t('passport.detail.transferPending', { date: dayLabel(d.transfer_expires_at) })}</p> : null}
      {problem}
      {d.transfer_expires_at || code ? <Button variant="secondary" loading={cancel.isPending} onClick={() => cancel.mutate()}>{t('passport.transfer.cancel')}</Button> : <Button variant="secondary" loading={start.isPending} onClick={() => start.mutate()}>{t('passport.transfer.start')}</Button>}
    </Section>
  );
}

function DisposeSection({ d }: { d: Device }) {
  const t = useT();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [reason, setReason] = useState<(typeof DISPOSE_REASONS)[number]>('recycled');
  const [open, setOpen] = useState(false);
  const dispose = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/devices/{device_id}/dispose', { params: { path: { device_id: d.id } }, body: { reason } })),
    onSuccess: (x) => qc.setQueryData(['me', 'device', d.id], x),
  });
  const problem = useProblem(dispose.error);
  return (
    <Section title={t('passport.dispose.title')}>
      {open ? (
        <>
          <p className="text-sm text-gray-600">{t('passport.dispose.help')}</p>
          <label className="block space-y-1 text-sm font-medium">{t('passport.dispose.reason')}
            <select className={select} value={reason} onChange={(e) => setReason(e.target.value as typeof reason)}>
              {DISPOSE_REASONS.map((r) => <option key={r} value={r}>{t(`passport.dispose.reasons.${r}`)}</option>)}
            </select>
          </label>
          {problem}
          <Button variant="danger" loading={dispose.isPending} onClick={() => dispose.mutate()}>{t('passport.dispose.confirm')}</Button>
        </>
      ) : <Button variant="ghost" onClick={() => setOpen(true)}>{t('passport.detail.retire')}</Button>}
    </Section>
  );
}

/** One of my devices: verified history, identity, the public QR page, sharing, transfer and private notes. */
export function DevicePage({ id }: { id: string }) {
  const t = useT();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ['me', 'device', id], queryFn: async () => unwrap(await auth.client.GET('/v1/me/devices/{device_id}', { params: { path: { device_id: id }, query: { lang: apiLang() } } })) });
  const toggle = useMutation({
    mutationFn: async (v: boolean) => unwrap(await auth.client.PATCH('/v1/me/devices/{device_id}', { params: { path: { device_id: id } }, body: { public_history: v } })),
    onSuccess: (x) => qc.setQueryData(['me', 'device', id], x),
  });
  const d = q.data;
  const problem = useProblem(q.error, toggle.error);
  if (!d) return <main className="mx-auto max-w-md p-6">{problem ?? <p role="status" aria-busy="true">…</p>}</main>;
  const active = d.status === 'active';
  return (
    <main className="mx-auto max-w-md space-y-5 p-6 pb-16">
      <Link href="/me/devices" className="text-sm text-teal-800 underline">{t('passport.detail.back')}</Link>
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">{deviceName(d)}</h1>
        <p className="text-sm text-gray-600">{[d.category, ...identifierLines(d, t)].join(' · ')}</p>
        <p className="text-xs text-gray-600">{t(`passport.status.${d.status}`)}{d.provisional ? ` · ${t('passport.provisional')}` : ''}</p>
      </header>
      {active ? <Link href={`/me/advisor?device=${d.id}`} className="inline-flex min-h-12 w-full items-center justify-center rounded-lg border border-gray-300 px-4 font-semibold">{t('advisor.open')}</Link> : null}
      {active ? <Link href={`/me/trade-ins/new?device=${d.id}`} className="inline-flex min-h-12 w-full items-center justify-center rounded-lg border border-gray-300 px-4 font-semibold">{t('tradeIn.start')}</Link> : null}
      <Link href="/me/trade-ins" className="block text-sm text-teal-800 underline">{t('tradeIn.title')}</Link>
      <ChainBadge chain={d.chain} t={t} />
      {active ? <Section title={t('value.title')}><ValueTracker deviceId={d.id} /></Section> : null}
      <Section title={t('passport.detail.history')}><Timeline events={d.events} t={t} /></Section>
      <Section title={t('passport.detail.public')}>
        <p className="text-sm text-gray-600">{t('passport.detail.publicHelp')}</p>
        <QrImage url={d.public_url} label={t('passport.detail.qr')} />
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => void navigator.clipboard?.writeText(d.public_url)}>{t('passport.detail.copy')}</Button>
          <a className="inline-flex min-h-12 w-full items-center justify-center rounded-lg border border-gray-300 px-4 font-semibold" href={d.public_url} target="_blank" rel="noreferrer">{t('passport.detail.print')}</a>
        </div>
        <label className="flex min-h-12 items-center gap-3"><input type="checkbox" className="size-5" checked={d.public_history} disabled={toggle.isPending} onChange={(e) => toggle.mutate(e.target.checked)} />{t('passport.detail.showHistory')}</label>
      </Section>
      {active ? (
        <>
          <Section title={t('care.check.title')}><GuidedCheck deviceId={d.id} /></Section>
          <HealthSection id={d.id} />
          <KnowMyDevice deviceId={d.id} />
          <ShareSection d={d} />
          <Link href={`/cheki/new?device=${d.id}`} className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('cheki.book')}</Link>
          <TransferSection d={d} />
          <NotesSection d={d} />
          <DisposeSection d={d} />
        </>
      ) : null}
    </main>
  );
}
