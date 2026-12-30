'use client';

import { unwrap } from '@rekebo/api-client';
import { outcome, type ChekiAnswer } from '@rekebo/validators';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { uploadInspectionPhoto } from './photos';
import { card, day, page, useDeviceKinds, useDistricts, useIntentKey } from '@/features/fleet/common';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { publicClient } from '@/lib/public-client';
import { ReportCard, rwf, type Inspection, type Inspector } from './common';

function ProfileForm({ initial }: { initial: Inspector | null }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const districts = useDistricts();
  const kinds = useDeviceKinds();
  const info = useQuery({ queryKey: ['cheki', 'info'], queryFn: async () => unwrap(await publicClient().GET('/v1/public/cheki/info')) });
  const [body, setBody] = useState({
    display_name: initial?.display_name ?? '', contact_phone: initial?.contact_phone ?? '', bio: initial?.bio ?? '',
    experience_years: initial?.experience_years ?? 0, district_id: initial?.district_id ?? '',
    category_ids: initial?.category_ids ?? [], accepting: initial?.accepting ?? true,
  });
  const [agreed, setAgreed] = useState(false);
  const set = (part: Partial<typeof body>) => setBody((b) => ({ ...b, ...part }));
  const save = useMutation({
    mutationFn: async () => unwrap(await auth.client.PUT('/v1/me/cheki/inspector', { params: { query: { lang } }, body: { ...body, conduct_version: info.data!.conduct_version } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['cheki'] }),
  });
  return (
    <form className="space-y-3" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }}>
      <label className={fieldLabel}>{t('cheki.apply.name')}<input className={field} required minLength={2} maxLength={80} value={body.display_name} onChange={(e) => set({ display_name: e.target.value })} /></label>
      <label className={fieldLabel}>{t('cheki.phone')}<input className={field} required inputMode="tel" minLength={6} maxLength={20} value={body.contact_phone} onChange={(e) => set({ contact_phone: e.target.value })} /></label>
      <label className={fieldLabel}>{t('cheki.apply.bio')}<textarea className={field} maxLength={600} value={body.bio} onChange={(e) => set({ bio: e.target.value })} /></label>
      <label className={fieldLabel}>{t('cheki.apply.years')}<input className={field} type="number" min={0} max={60} required value={body.experience_years} onChange={(e) => set({ experience_years: Number(e.target.value) })} /></label>
      <label className={fieldLabel}>{t('cheki.district')}
        <select className={field} required value={body.district_id} onChange={(e) => set({ district_id: e.target.value })}>
          <option value="">—</option>
          {districts.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
      </label>
      <fieldset>
        <legend className="text-sm font-medium">{t('cheki.apply.kinds')}</legend>
        {kinds.map((c) => (
          <Checkbox key={c.id} label={c.name} checked={body.category_ids.includes(c.id)} onChange={(e) => set({ category_ids: e.target.checked ? [...body.category_ids, c.id] : body.category_ids.filter((x) => x !== c.id) })} />
        ))}
      </fieldset>
      <Checkbox label={t('cheki.apply.accepting')} checked={body.accepting} onChange={(e) => set({ accepting: e.target.checked })} />
      <Checkbox label={t('cheki.apply.conduct')} checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
      {initial?.status === 'approved' ? <p className="text-sm text-gray-600">{t('cheki.apply.recheck')}</p> : null}
      <Problem error={save.error} />
      <Button type="submit" loading={save.isPending} disabled={!agreed || !info.data || body.category_ids.length === 0 || body.category_ids.length > 8}>{t('cheki.apply.send')}</Button>
    </form>
  );
}

export function InspectorDesk() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const me = useQuery({ queryKey: ['cheki', 'me', lang], queryFn: async () => unwrap(await auth.client.GET('/v1/me/cheki/inspector', { params: { query: { lang } } })) });
  const jobs = useQuery({ queryKey: ['cheki', 'jobs', lang], enabled: !!me.data, queryFn: async () => unwrap(await auth.client.GET('/v1/me/cheki/jobs', { params: { query: { lang } } })) });
  const qc = useQueryClient();
  const take = useMutation({
    mutationFn: async (id: string) => unwrap(await auth.client.POST('/v1/cheki/inspections/{inspection_id}/accept', { params: { path: { inspection_id: id } } })),
    onSettled: () => void qc.invalidateQueries({ queryKey: ['cheki'] }),
  });
  const p = me.data;
  return (
    <main className={page}>
      <h1 className="text-2xl font-bold">{t('cheki.apply.title')}</h1>
      <Problem error={me.error ?? jobs.error ?? take.error} />
      {p ? (
        <div className={card}>
          <p className="font-semibold">{t(`cheki.standing.${p.status}`)} {p.status_note}</p>
          {p.certified_until ? <p className="text-sm">{t('cheki.certifiedUntil', { date: day(p.certified_until) })}</p> : null}
          <p className="text-sm">{t('cheki.record', { reports: p.record.reports, passed: p.record.audits_passed, failed: p.record.audits_failed })}</p>
          {p.owed > 0 ? <p className="text-sm font-semibold">{t('cheki.owed', { amount: rwf(p.owed) })}</p> : null}
        </div>
      ) : null}
      {jobs.data && p?.certified ? (
        <section className="space-y-2">
          <h2 className="font-semibold">{t('cheki.open')}</h2>
          {jobs.data.open.length === 0 ? <p className="text-sm">{t('cheki.noOpen')}</p> : null}
          {jobs.data.open.map((j) => (
            <div key={j.id} className={card}>
              <p className="font-semibold">{j.title}</p>
              <p className="text-sm text-gray-600">{j.category_name} · {j.district_name} · {t('cheki.yourShare', { fee: rwf(j.fee), share: rwf(j.platform_fee ?? 0) })}</p>
              <Button loading={take.isPending && take.variables === j.id} onClick={() => take.mutate(j.id)}>{t('cheki.accept')}</Button>
            </div>
          ))}
        </section>
      ) : null}
      {jobs.data?.mine.length ? (
        <section className="space-y-2">
          <h2 className="font-semibold">{t('cheki.jobs')}</h2>
          {jobs.data.mine.map((j) => (
            <Link key={j.id} href={`/cheki/${j.id}`} className="block rounded-lg border border-gray-200 p-3">
              <span className="font-semibold">{j.title}</span>
              <span className="block text-sm text-gray-600">{t(`cheki.status.${j.status}`)}</span>
            </Link>
          ))}
        </section>
      ) : null}
      {me.isSuccess ? (
        <details open={!p} className={card}>
          <summary className="min-h-12 py-3 font-semibold">{t('cheki.apply.title')}</summary>
          <ProfileForm initial={p ?? null} />
        </details>
      ) : null}
    </main>
  );
}

const ANSWERS = ['pass', 'fail', 'na'] as const;

export function InspectorView({ job }: { job: Inspection }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const keyFor = useIntentKey();
  const path = { inspection_id: job.id };
  const [answers, setAnswers] = useState<Record<string, ChekiAnswer>>({});
  const [match, setMatch] = useState(false);
  const [summary, setSummary] = useState('');
  const [method, setMethod] = useState<'momo' | 'cash'>('momo');
  const [ref, setRef] = useState('');
  const [photos, setPhotos] = useState<Photo[]>([]);
  const refresh = () => void qc.invalidateQueries({ queryKey: ['cheki'] });
  const release = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/cheki/inspections/{inspection_id}/release', { params: { path } })), onSuccess: refresh });
  const submit = useMutation({
    mutationFn: async () => {
      const body = { answers, identity_match: match, summary, payment_method: method, payment_ref: method === 'momo' ? ref : '', photo_media_ids: photos.map((p) => p.id) };
      return unwrap(await auth.client.POST('/v1/cheki/inspections/{inspection_id}/report', { params: { path, header: { 'Idempotency-Key': keyFor(body) }, query: { lang } }, body }));
    },
    onSuccess: () => { keyFor.done(); refresh(); },
  });
  const complete = job.checklist.every((i) => answers[i.key]);
  const preview = complete ? outcome(job.checklist, answers, match) : null;
  return (
    <>
      <p className="text-sm">{t('cheki.yourShare', { fee: rwf(job.fee), share: rwf(job.platform_fee ?? 0) })}</p>
      {job.note ? <p className="text-sm">{job.note}</p> : null}
      {job.contact?.phone ? <a className="inline-flex min-h-12 items-center text-teal-700 underline" href={`tel:${job.contact.phone}`}>{t('cheki.call', { phone: job.contact.phone })}</a> : null}
      {job.shop ? <p className="text-sm">{job.shop.name} {job.shop.phone}</p> : null}
      {job.identifiers ? <p className="text-sm">{t('cheki.last4', { imei: job.identifiers.imei_last4 ?? '—', serial: job.identifiers.serial_last4 ?? '—' })}</p> : null}
      {job.report ? <ReportCard report={job.report} /> : null}
      <Problem error={release.error ?? submit.error} />
      {job.status === 'accepted' ? (
        <form className="space-y-3" onSubmit={(e: FormEvent) => { e.preventDefault(); submit.mutate(); }}>
          <h2 className="font-semibold">{t('cheki.report')}</h2>
          {job.checklist.map((i) => (
            <label key={i.key} className={fieldLabel}>{i.label}{i.critical ? ` (${t('cheki.critical')})` : ''}
              <select className={field} required value={answers[i.key] ?? ''} onChange={(e) => setAnswers((a) => ({ ...a, [i.key]: e.target.value as ChekiAnswer }))}>
                <option value="">—</option>
                {ANSWERS.map((v) => <option key={v} value={v}>{t(`cheki.answer.${v}`)}</option>)}
              </select>
            </label>
          ))}
          <Checkbox label={t('cheki.identity')} checked={match} onChange={(e) => setMatch(e.target.checked)} />
          <MultiPhoto auth={auth} purpose="evidence" upload={(file) => uploadInspectionPhoto(auth, file)} value={photos} onChange={setPhotos} max={6} capture label={t('cheki.photos')} hint={t('cheki.photosHint')} />
          <label className={fieldLabel}>{t('cheki.summary')}<textarea className={field} maxLength={600} value={summary} onChange={(e) => setSummary(e.target.value)} /></label>
          <label className={fieldLabel}>{t('cheki.paidBy')}
            <select className={field} value={method} onChange={(e) => setMethod(e.target.value as typeof method)}>
              <option value="momo">{t('cheki.momo')}</option>
              <option value="cash">{t('cheki.cash')}</option>
            </select>
          </label>
          {method === 'momo' ? <label className={fieldLabel}>{t('cheki.ref')}<input className={field} required maxLength={40} value={ref} onChange={(e) => setRef(e.target.value)} /></label> : null}
          {preview ? <Alert kind="info">{t(`cheki.result.${preview.result}`)} · {t('cheki.grade', { grade: preview.grade.toUpperCase() })}</Alert> : null}
          <p className="text-sm text-gray-600">{t('cheki.final')}</p>
          <Button type="submit" loading={submit.isPending} disabled={!complete}>{t('cheki.submit')}</Button>
          <Button variant="ghost" loading={release.isPending} onClick={() => release.mutate()}>{t('cheki.release')}</Button>
        </form>
      ) : null}
    </>
  );
}
