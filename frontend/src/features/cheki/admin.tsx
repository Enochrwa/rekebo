'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { card } from '@/features/fleet/common';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { can } from '@/lib/permissions';
import { ChecklistEditor } from './checklists';
import { ReportCard, rwf, type Inspector } from './common';

function useAct() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin', 'cheki'] }) });
}

function InspectorRow({ row: r }: { row: Inspector }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const { user } = useAuthState();
  const act = useAct();
  const [note, setNote] = useState('');
  const [amount, setAmount] = useState('');
  const [reference, setReference] = useState('');
  const path = { inspector_id: r.id };
  const decide = (decision: 'approve' | 'reject' | 'suspend') => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/cheki/inspectors/{inspector_id}/decision', { params: { path }, body: { decision, note } })));
  return (
    <li className={card}>
      <p className="font-semibold">{r.display_name} · {t(`cheki.standing.${r.status}`)}</p>
      <p className="text-sm text-gray-600">{r.district_name} · {r.contact_phone} · {r.experience_years}</p>
      <p className="text-sm">{r.bio}</p>
      <p className="text-sm">{t('cheki.record', { reports: r.record.reports, passed: r.record.audits_passed, failed: r.record.audits_failed })}</p>
      {r.owed !== 0 ? <p className="text-sm font-semibold">{t('cheki.owed', { amount: rwf(r.owed) })}</p> : null}
      <Problem error={act.error} />
      <label className={fieldLabel}>{t('cheki.admin.note')}<input className={field} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></label>
      <Button onClick={() => decide('approve')}>{t('cheki.admin.approve')}</Button>
      {r.status === 'applied' ? <Button variant="ghost" onClick={() => decide('reject')}>{t('cheki.admin.reject')}</Button> : null}
      {r.status === 'approved' ? <Button variant="ghost" onClick={() => decide('suspend')}>{t('cheki.admin.suspend')}</Button> : null}
      {r.owed > 0 && can(user?.roles ?? null, 'inspectors.payments') ? (
        <details>
          <summary className="min-h-12 py-3 text-teal-700">{t('cheki.admin.payment')}</summary>
          <label className={fieldLabel}>{t('cheki.admin.amount')}<input className={field} inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} /></label>
          <label className={fieldLabel}>{t('cheki.ref')}<input className={field} minLength={4} maxLength={40} value={reference} onChange={(e) => setReference(e.target.value)} /></label>
          <Button disabled={!Number(amount) || reference.length < 4} loading={act.isPending} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/cheki/inspectors/{inspector_id}/remittances', { params: { path }, body: { amount: Number(amount), reference } })))}>{t('cheki.admin.record')}</Button>
        </details>
      ) : null}
    </li>
  );
}

export function AdminCheki() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const act = useAct();
  const numbers = useQuery({ queryKey: ['admin', 'cheki', 'numbers'], retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/admin/cheki/numbers')) });
  const people = useQuery({ queryKey: ['admin', 'cheki', 'people', lang], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/cheki/inspectors', { params: { query: { lang } } })) });
  const complaints = useQuery({ queryKey: ['admin', 'cheki', 'complaints'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/cheki/complaints')) });
  const audits = useQuery({ queryKey: ['admin', 'cheki', 'audits', lang], refetchOnWindowFocus: false, queryFn: async () => unwrap(await auth.client.GET('/v1/admin/cheki/audits', { params: { query: { lang } } })) });
  const n = numbers.data;
  return (
    <div className="space-y-4">
      <Problem error={people.error ?? complaints.error ?? audits.error ?? act.error} />
      {n ? (
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {([['certified', n.certified_inspectors], ['waiting', n.waiting_applications], ['reports', n.reports], ['auditsPassed', n.audits_passed], ['auditsFailed', n.audits_failed], ['openComplaints', n.open_complaints], ['openJobs', n.open_jobs]] as const).map(([k, v]) => (
            <div key={k} className={card}><dt className="text-xs text-gray-600">{t(`cheki.admin.${k}`)}</dt><dd className="text-xl font-bold">{v}</dd></div>
          ))}
        </dl>
      ) : null}
      <h2 className="font-semibold">{t('cheki.admin.complaints')}</h2>
      <ul className="space-y-2">
        {complaints.data?.map((c) => (
          <li key={c.id} className={card}>
            <p className="font-semibold">{c.title} · {t(`cheki.reason.${c.reason}`)}</p>
            <p className="text-sm">{c.detail} {c.inspector?.display_name} {c.report_code}</p>
            {([true, false] as const).map((upheld) => (
              <Button key={String(upheld)} variant={upheld ? 'primary' : 'ghost'} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/cheki/complaints/{complaint_id}/decide', { params: { path: { complaint_id: c.id } }, body: { upheld, note: '' } })))}>{t(upheld ? 'cheki.admin.uphold' : 'cheki.admin.dismiss')}</Button>
            ))}
          </li>
        ))}
      </ul>
      <h2 className="font-semibold">{t('cheki.admin.applications')}</h2>
      <ul className="space-y-2">{people.data?.map((r) => <InspectorRow key={r.id} row={r} />)}</ul>
      <ChecklistEditor />
      <h2 className="font-semibold">{t('cheki.admin.audits')}</h2>
      <ul className="space-y-2">
        {audits.data?.map((a) => (
          <li key={a.inspection_id} className={card}>
            <ReportCard report={a.report} />
            {(['passed', 'failed'] as const).map((verdict) => (
              <Button key={verdict} variant={verdict === 'passed' ? 'primary' : 'ghost'} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/cheki/inspections/{inspection_id}/audit', { params: { path: { inspection_id: a.inspection_id } }, body: { verdict, note: '' } })))}>{t(`cheki.admin.${verdict}`)}</Button>
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}
