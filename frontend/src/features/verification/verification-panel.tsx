'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { problemRef } from '@/lib/api-errors';
import { MAX_EVIDENCE, MAX_NOTE, MIN_EVIDENCE, isOpen, validateRequest } from './rules';

export function VerificationPanel({ businessId, isOwner, now = () => new Date() }: { businessId: string; isOwner: boolean; now?: () => Date }) {
  const t = useTranslations();
  const locale = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [files, setFiles] = useState<Photo[]>([]);
  const [more, setMore] = useState<Photo[]>([]);
  const [note, setNote] = useState('');
  const [show, setShow] = useState(false);
  const path = { business_id: businessId };

  const status = useQuery({
    queryKey: ['verification', businessId],
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/verification', { params: { path } })),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ['verification', businessId] });
  const submit = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/verification-requests', { params: { path }, body: { evidence_media_ids: files.map((f) => f.id), note: note.trim() || null } })),
    onSuccess: async () => { setFiles([]); setNote(''); setShow(false); await refresh(); },
  });
  const withdraw = useMutation({
    mutationFn: async (id: string) => {
      const r = await auth.client.DELETE('/v1/businesses/{business_id}/verification-requests/{request_id}', { params: { path: { ...path, request_id: id } } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: refresh,
  });
  const addEvidence = useMutation({
    mutationFn: async (id: string) => unwrap(await auth.client.POST('/v1/businesses/{business_id}/verification-requests/{request_id}/evidence', { params: { path: { ...path, request_id: id } }, body: { media_ids: more.map((m) => m.id) } })),
    onSuccess: async () => { setMore([]); await refresh(); },
  });

  if (status.isError) return <Alert kind="error">{t('errors.generic')}</Alert>;
  if (!status.data) return <p role="status" className="text-gray-600">…</p>;
  const v = status.data;
  const open = v.open_request;
  const fmt = (iso: string) => new Intl.DateTimeFormat(locale === 'rw' ? 'en' : locale, { dateStyle: 'medium' }).format(new Date(iso));
  const problem = submit.error ?? withdraw.error ?? addEvidence.error;
  const pr = problem ? problemRef(problem) : null;
  const formError = show ? validateRequest(files.length, note) : null;
  void now;

  return (
    <div className="space-y-6">
      <section aria-labelledby="tier-h" className="space-y-2 rounded-lg border border-gray-200 bg-white p-4">
        <h2 id="tier-h" className="text-lg font-semibold">{t('verification.currentTier')}</h2>
        <p className="text-2xl font-bold text-teal-700">{t(`duka.tier.${v.tier}`)}</p>
        {v.tier_since ? <p className="text-sm text-gray-600">{t('verification.since', { date: fmt(v.tier_since) })}</p> : null}
      </section>

      <Alert kind="info">{t('verification.honest')}</Alert>
      {pr ? <Alert kind="error">{t(pr.key, pr.values)}</Alert> : null}

      {open ? (
        <section aria-labelledby="open-h" className="space-y-3 rounded-lg border border-gold-500 bg-gold-50 p-4">
          <h2 id="open-h" className="text-lg font-semibold">{t('verification.openRequest')}</h2>
          <p>{t(`verification.status.${open.status}`)} · {t('verification.evidenceCount', { count: open.evidence_count })}</p>
          {open.status === 'needs_info' ? (
            <div className="space-y-3">
              <Alert kind="info">{open.decision_note ? `${t('verification.reviewerAsks')}: ${open.decision_note}` : t('verification.needsInfoBody')}</Alert>
              {isOwner ? (
                <>
                  <MultiPhoto auth={auth} purpose="evidence" value={more} onChange={setMore} max={MAX_EVIDENCE} label={t('verification.moreEvidence')} />
                  <Button loading={addEvidence.isPending} disabled={more.length === 0} onClick={() => addEvidence.mutate(open.id)}>{t('verification.sendEvidence')}</Button>
                </>
              ) : null}
            </div>
          ) : <p className="text-sm text-gray-700">{t('verification.waiting')}</p>}
          {isOwner ? <Button variant="secondary" loading={withdraw.isPending} onClick={() => withdraw.mutate(open.id)}>{t('verification.withdraw')}</Button> : null}
        </section>
      ) : isOwner && v.tier !== 'trusted' ? (
        <form noValidate className="space-y-4 rounded-lg border border-gray-200 bg-white p-4" onSubmit={(e) => { e.preventDefault(); setShow(true); if (!validateRequest(files.length, note)) submit.mutate(); }}>
          <h2 className="text-lg font-semibold">{t('verification.requestTitle')}</h2>
          <p className="text-sm text-gray-700">{t('verification.requestBody', { min: MIN_EVIDENCE })}</p>
          <MultiPhoto auth={auth} purpose="evidence" value={files} onChange={setFiles} max={MAX_EVIDENCE} label={t('verification.evidence')} hint={t('verification.evidenceHint')} />
          <label className="block space-y-1 text-sm font-medium">
            {t('verification.note')}
            <textarea value={note} maxLength={MAX_NOTE} rows={3} onChange={(e) => setNote(e.target.value)} className="w-full rounded-lg border border-gray-300 p-3 text-base font-normal" />
          </label>
          {formError ? <Alert kind="error">{t(`problems.${formError}`, { min: MIN_EVIDENCE })}</Alert> : null}
          <Button type="submit" loading={submit.isPending}>{t('verification.submit')}</Button>
        </form>
      ) : null}

      {v.events.length > 0 ? (
        <section aria-labelledby="hist-h" className="space-y-2">
          <h2 id="hist-h" className="text-lg font-semibold">{t('verification.history')}</h2>
          <ul className="space-y-2">
            {v.events.map((e) => (
              <li key={e.id} className="rounded-lg border border-gray-200 bg-white p-3 text-sm">
                <p className="font-medium">{t(`duka.tier.${e.from_tier}`)} → {t(`duka.tier.${e.to_tier}`)}</p>
                <p className="text-gray-600">{fmt(e.at)} · {t(`verification.by.${e.by_role}`)}{e.reason_code ? ` · ${e.reason_code}` : ''}</p>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {v.requests.filter((r) => !isOpen(r.status)).length > 0 ? (
        <section aria-labelledby="past-h" className="space-y-2">
          <h2 id="past-h" className="text-lg font-semibold">{t('verification.pastRequests')}</h2>
          <ul className="space-y-2">
            {v.requests.filter((r) => !isOpen(r.status)).map((r) => (
              <li key={r.id} className="rounded-lg border border-gray-200 bg-white p-3 text-sm">
                <p className="font-medium">{t(`verification.status.${r.status}`)} · {fmt(r.created_at)}</p>
                {r.decision_note ? <p className="text-gray-700">{r.decision_note}</p> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
