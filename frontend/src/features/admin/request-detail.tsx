'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { pickVariant } from '@/lib/format';
import { can } from '@/lib/permissions';
import { REJECT_REASONS, decisionBody, validateDecision, type DecisionForm } from './rules';
import { ShopTools } from './shop-tools';

const CHECKLIST = ['signage_visible', 'address_matches', 'equipment_present', 'owner_present', 'open_for_business'];

export function RequestDetail({ id }: { id: string }) {
  const t = useTranslations();
  const locale = useLocale();
  const auth = useAuthManager();
  const { user } = useAuthState();
  const qc = useQueryClient();
  const path = { request_id: id };
  const detail = useQuery({ queryKey: ['admin', 'request', id], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/verification-requests/{request_id}', { params: { path } })) });
  const [form, setForm] = useState<DecisionForm>({ decision: 'approve', identityChecked: false, premisesChecked: false, reason: '', note: '' });
  const [show, setShow] = useState(false);
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: ['admin', 'request', id] }), qc.invalidateQueries({ queryKey: ['admin', 'queue'] })]);
  const decide = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/admin/verification-requests/{request_id}/decision', { params: { path }, body: decisionBody(form) })), onSuccess: refresh });
  const qa = useMutation({ mutationFn: async (confirm: boolean) => unwrap(await auth.client.POST('/v1/admin/verification-requests/{request_id}/qa', { params: { path }, body: confirm ? { confirm } : { confirm, reason: 'qa_overturned' } })), onSuccess: refresh });

  if (detail.isError) return <Alert kind="error">{t(problemRef(detail.error).key)}</Alert>;
  if (!detail.data) return <p role="status" className="text-gray-600">…</p>;
  const { request: r, business: b, evidence, premises_check: pc, events } = detail.data;
  const fmt = (iso: string) => new Intl.DateTimeFormat(locale === 'rw' ? 'en' : locale, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));
  const open = r.status === 'pending' || r.status === 'needs_info';
  const problem = show ? validateDecision(form) : null;
  const pr = decide.error ? problemRef(decide.error) : qa.error ? problemRef(qa.error) : null;
  const set = (p: Partial<DecisionForm>) => setForm({ ...form, ...p });

  return (
    <div className="space-y-6">
      <Link href="/admin/queue" className="text-sm text-teal-700 underline">{t('admin.queue.back')}</Link>
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">{b.name}</h1>
        <p className="text-sm text-gray-700">{t(`duka.tier.${b.tier}`)} → {t(`duka.tier.${r.requested_tier}`)} · {t(`verification.status.${r.status}`)} · {t(`admin.queue.source.${r.source}`)}</p>
        <p className="text-sm text-gray-600">{[b.contact_phone, b.address_hint].filter(Boolean).join(' · ')} · <Link className="underline" href={`/${b.slug}`}>{t('shop.view')}</Link></p>
      </header>

      <section aria-labelledby="ev-h" className="space-y-2">
        <h2 id="ev-h" className="text-lg font-semibold">{t('admin.detail.evidence')}</h2>
        <p className="text-sm text-gray-600">{t('admin.detail.signedUrlNote')}</p>
        {evidence.length === 0 ? <p className="text-gray-600">{t('admin.detail.noEvidence')}</p> : null}
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {evidence.map((e, i) => {
            const thumb = pickVariant(e.variants, ['w480']);
            const full = pickVariant(e.variants, ['w1600', 'w480']);
            return thumb ? <li key={e.id}><a href={full?.url ?? thumb.url} target="_blank" rel="noopener noreferrer"><img src={thumb.url} alt={t('admin.detail.evidenceN', { n: i + 1 })} loading="lazy" className="aspect-[4/3] w-full rounded-lg border border-gray-200 object-cover" /></a></li> : null;
          })}
        </ul>
      </section>

      <section aria-labelledby="pc-h" className="space-y-2">
        <h2 id="pc-h" className="text-lg font-semibold">{t('admin.detail.premises')}</h2>
        {pc ? (
          <div className="space-y-2 rounded-lg border border-gray-200 bg-white p-3 text-sm">
            <p>{t(`agent.result.${pc.result}`)} · {pc.distance_m != null ? t('admin.detail.distance', { m: pc.distance_m }) : t('problems.premises.no_pin')} · {t('admin.detail.photos', { count: pc.photo_count })} · {pc.owner_consented ? t('admin.detail.consented') : t('problems.premises.consent_missing')}</p>
            <ul className="grid grid-cols-1 gap-1">{CHECKLIST.map((k) => <li key={k}>{pc.checklist[k] ? '✓' : '✗'} {t(`agent.checklist.${k}`)}</li>)}</ul>
            {pc.notes ? <p className="text-gray-700">{pc.notes}</p> : null}
            <p className="text-gray-500">{fmt(pc.created_at)}</p>
          </div>
        ) : <p className="text-gray-600">{t('admin.detail.noPremises')}</p>}
      </section>

      {r.qa_state === 'pending' && can(user?.roles, 'verification.review') ? (
        <section aria-labelledby="qa-h" className="space-y-2 rounded-lg border border-gold-500 bg-gold-50 p-3">
          <h2 id="qa-h" className="text-lg font-semibold">{t('admin.detail.qaTitle')}</h2>
          <p className="text-sm">{t('admin.detail.qaBody')}</p>
          <div className="flex gap-2"><Button loading={qa.isPending} onClick={() => qa.mutate(true)}>{t('admin.detail.qaConfirm')}</Button><Button variant="danger" loading={qa.isPending} onClick={() => qa.mutate(false)}>{t('admin.detail.qaOverturn')}</Button></div>
        </section>
      ) : null}

      {open ? (
        <form noValidate className="space-y-4 rounded-lg border border-gray-200 bg-white p-4" onSubmit={(e) => { e.preventDefault(); setShow(true); if (!validateDecision(form)) decide.mutate(); }}>
          <h2 className="text-lg font-semibold">{t('admin.decision.title')}</h2>
          <fieldset className="grid grid-cols-3 gap-2">
            <legend className="sr-only">{t('admin.decision.title')}</legend>
            {(['approve', 'reject', 'needs_info'] as const).map((d) => <label key={d} className={`flex min-h-12 cursor-pointer items-center justify-center rounded-lg border text-center text-sm font-semibold ${form.decision === d ? 'border-teal-600 bg-teal-50' : 'border-gray-300'}`}><input type="radio" name="decision" className="sr-only" checked={form.decision === d} onChange={() => set({ decision: d })} />{t(`admin.decision.${d}`)}</label>)}
          </fieldset>
          {form.decision === 'approve' ? (
            <div className="space-y-1">
              <Checkbox label={t('admin.decision.identityChecked')} checked={form.identityChecked} onChange={(e) => set({ identityChecked: e.target.checked })} />
              <Checkbox label={t('admin.decision.premisesChecked')} checked={form.premisesChecked} onChange={(e) => set({ premisesChecked: e.target.checked })} />
            </div>
          ) : null}
          {form.decision === 'reject' ? (
            <label className="block space-y-1 text-sm font-medium">{t('admin.decision.reason')}
              <select value={form.reason} onChange={(e) => set({ reason: e.target.value as DecisionForm['reason'] })} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
                <option value="">{t('catalogue.template.choose')}</option>
                {REJECT_REASONS.map((x) => <option key={x} value={x}>{t(`admin.decision.reasons.${x}`)}</option>)}
              </select>
            </label>
          ) : null}
          <label className="block space-y-1 text-sm font-medium">{t('admin.decision.note')}{form.decision === 'needs_info' ? ' *' : ''}
            <textarea value={form.note} maxLength={500} rows={3} onChange={(e) => set({ note: e.target.value })} className="w-full rounded-lg border border-gray-300 p-3 text-base font-normal" />
          </label>
          {problem ? <Alert kind="error">{t(`problems.${problem}`)}</Alert> : null}
          {pr ? <Alert kind="error">{t(pr.key, pr.values)}</Alert> : null}
          <Button type="submit" loading={decide.isPending}>{t('admin.decision.submit')}</Button>
        </form>
      ) : (
        <Alert kind="info">{t('admin.decision.closed', { status: t(`verification.status.${r.status}`) })}{r.decision_note ? ` — ${r.decision_note}` : ''}</Alert>
      )}
      {decide.isSuccess ? <Alert kind="success">{t('admin.decision.done')}</Alert> : null}

      <section aria-labelledby="hist-h" className="space-y-2">
        <h2 id="hist-h" className="text-lg font-semibold">{t('verification.history')}</h2>
        <ul className="space-y-1 text-sm">{events.map((e) => <li key={e.id}>{fmt(e.at)} · {t(`duka.tier.${e.from_tier}`)} → {t(`duka.tier.${e.to_tier}`)} · {e.kind} · {e.by_role}{e.reason_code ? ` · ${e.reason_code}` : ''}</li>)}</ul>
      </section>

      <ShopTools businessId={b.id} initialTier={b.tier} initialStatus={b.status} />
    </div>
  );
}
