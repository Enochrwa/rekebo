'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { card, page, useDistricts, useIntentKey } from '@/features/fleet/common';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { publicClient } from '@/lib/public-client';
import { ReportCard, rwf, type Inspection } from './common';

export function MyInspections() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const mine = useQuery({ queryKey: ['cheki', 'mine', lang], queryFn: async () => unwrap(await auth.client.GET('/v1/me/cheki/inspections', { params: { query: { lang } } })) });
  return (
    <main className={page}>
      <h1 className="text-2xl font-bold">{t('cheki.title')}</h1>
      <p className="text-sm text-gray-600">{t('cheki.intro')}</p>
      <Problem error={mine.error} />
      <h2 className="font-semibold">{t('cheki.mine')}</h2>
      {mine.data?.length === 0 ? <p className="text-sm">{t('cheki.none')} {t('cheki.fromHint')}</p> : null}
      <ul className="space-y-2">
        {mine.data?.map((i) => (
          <li key={i.id}>
            <Link href={`/cheki/${i.id}`} className="block rounded-lg border border-gray-200 p-3">
              <span className="font-semibold">{i.title}</span>
              <span className="block text-sm text-gray-600">{t(`cheki.status.${i.status}`)}</span>
            </Link>
          </li>
        ))}
      </ul>
      <Link href="/cheki/inspector" className="inline-flex min-h-12 items-center font-semibold text-teal-700 underline">{t('cheki.becomeInspector')}</Link>
    </main>
  );
}

export function BookInspection({ listingId, deviceId }: { listingId: string | null; deviceId: string | null }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const router = useRouter();
  const keyFor = useIntentKey();
  const districts = useDistricts();
  const info = useQuery({ queryKey: ['cheki', 'info'], queryFn: async () => unwrap(await publicClient().GET('/v1/public/cheki/info')) });
  const [district, setDistrict] = useState('');
  const [phone, setPhone] = useState('');
  const [note, setNote] = useState('');
  const [share, setShare] = useState(false);
  const book = useMutation({
    mutationFn: async () => {
      const body = { ...(listingId ? { listing_id: listingId } : { device_id: deviceId }), district_id: district, contact_phone: phone, note, share_contact: share };
      return unwrap(await auth.client.POST('/v1/cheki/inspections', { params: { header: { 'Idempotency-Key': keyFor(body) }, query: { lang } }, body }));
    },
    onSuccess: (made) => { keyFor.done(); router.replace(`/cheki/${made.id}`); },
  });
  if (!listingId && !deviceId) return <MyInspections />;
  return (
    <main className={page}>
      <h1 className="text-2xl font-bold">{t('cheki.book')}</h1>
      <p className="text-sm text-gray-600">{t('cheki.intro')}</p>
      {info.data ? info.data.enabled ? <p className="font-semibold">{t('cheki.fee', { amount: rwf(info.data.fee) })}</p> : <Alert kind="info">{t('cheki.disabled')}</Alert> : null}
      <form className="space-y-3" onSubmit={(e: FormEvent) => { e.preventDefault(); book.mutate(); }}>
        <label className={fieldLabel}>{t('cheki.district')}
          <select className={field} required value={district} onChange={(e) => setDistrict(e.target.value)}>
            <option value="">—</option>
            {districts.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </label>
        <label className={fieldLabel}>{t('cheki.phone')}<input className={field} required inputMode="tel" autoComplete="tel" minLength={6} maxLength={20} value={phone} onChange={(e) => setPhone(e.target.value)} /></label>
        <label className={fieldLabel}>{t('cheki.note')}<input className={field} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></label>
        <Checkbox label={t('cheki.consent')} checked={share} onChange={(e) => setShare(e.target.checked)} />
        <Problem error={book.error} />
        <Button type="submit" loading={book.isPending} disabled={!share || !district || info.data?.enabled === false}>{t('cheki.send')}</Button>
      </form>
    </main>
  );
}

const REASONS = ['wrong_result', 'no_show', 'conduct', 'payment'] as const;

export function CustomerView({ job }: { job: Inspection }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { inspection_id: job.id };
  const [reason, setReason] = useState<(typeof REASONS)[number]>('wrong_result');
  const [detail, setDetail] = useState('');
  const refresh = () => void qc.invalidateQueries({ queryKey: ['cheki'] });
  const cancel = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/cheki/inspections/{inspection_id}/cancel', { params: { path } })), onSuccess: refresh });
  const complain = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/cheki/inspections/{inspection_id}/complaint', { params: { path }, body: { reason, detail } })), onSuccess: refresh });
  return (
    <>
      <p className="text-sm">{t('cheki.fee', { amount: rwf(job.fee) })}</p>
      {job.inspector ? <p className="font-semibold">{t('cheki.inspector', { name: job.inspector.display_name })}</p> : null}
      {job.contact?.phone ? <a className="inline-flex min-h-12 items-center text-teal-700 underline" href={`tel:${job.contact.phone}`}>{t('cheki.call', { phone: job.contact.phone })}</a> : null}
      {job.report ? (
        <>
          <ReportCard report={job.report} />
          <Link href={`/cheki/r/${job.report.code}`} className="block text-teal-700 underline">{t('cheki.openReport')}</Link>
        </>
      ) : null}
      {job.complaint ? <Alert kind="info">{t(`cheki.complaint.${job.complaint.status}`)} {job.complaint.decision_note}</Alert> : null}
      <Problem error={cancel.error ?? complain.error} />
      {job.status === 'requested' || job.status === 'accepted' ? <Button variant="ghost" loading={cancel.isPending} onClick={() => cancel.mutate()}>{t('cheki.cancel')}</Button> : null}
      {job.can_complain ? (
        <details className={card}>
          <summary className="min-h-12 py-3 font-semibold">{t('cheki.complain')}</summary>
          <select aria-label={t('cheki.complain')} className={field} value={reason} onChange={(e) => setReason(e.target.value as typeof reason)}>
            {REASONS.map((r) => <option key={r} value={r}>{t(`cheki.reason.${r}`)}</option>)}
          </select>
          <label className={fieldLabel}>{t('cheki.detail')}<input className={field} maxLength={600} value={detail} onChange={(e) => setDetail(e.target.value)} /></label>
          <Button variant="secondary" loading={complain.isPending} onClick={() => complain.mutate()}>{t('cheki.complain')}</Button>
        </details>
      ) : null}
    </>
  );
}

/** On a listing: the independent report that still describes it, and the way to ask for one. */
export function ListingCheki({ listingId }: { listingId: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const report = useQuery({ queryKey: ['cheki', 'listing', listingId, lang], retry: false, queryFn: async () => unwrap(await publicClient().GET('/v1/public/listings/{listing_id}/cheki', { params: { path: { listing_id: listingId }, query: { lang } } })) });
  return (
    <>
      {report.data ? <ReportCard report={report.data} /> : null}
      <Link href={`/cheki/new?listing=${listingId}`} className="flex min-h-12 items-center justify-center rounded-lg border border-gray-300 font-semibold">{t('cheki.book')}</Link>
    </>
  );
}
