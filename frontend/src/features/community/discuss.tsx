'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { input, label, Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';
import { publicApiUrl } from '@/lib/env';
import { newKey, REPORT_REASONS, subjectHref, type ReportReason, type SubjectKind, type TargetKind } from './api';

export function ReportButton({ kind, id, text }: { kind: TargetKind; id: string; text?: string }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<ReportReason>('not_true');
  const send = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/community/reports', { body: { target_kind: kind, target_id: id, reason } })),
  });
  if (send.isSuccess) return <Alert kind="success">{t('community.reportSent')}</Alert>;
  if (!open) return <Button variant="ghost" onClick={() => setOpen(true)}>{text ?? t('community.report')}</Button>;
  return (
    <div className="space-y-2">
      <label className={label}>{t('community.reason')}
        <select className={input} value={reason} onChange={(e) => setReason(e.target.value as ReportReason)}>
          {REPORT_REASONS.map((r) => <option key={r} value={r}>{t(`community.reasons.${r}`)}</option>)}
        </select>
      </label>
      <Problem error={send.error} />
      <Button variant="secondary" loading={send.isPending} onClick={() => send.mutate()}>{t('community.send')}</Button>
    </div>
  );
}

/** The picture for a WhatsApp status, and a plain share link. */
export function ShareLinks({ kind, id, title, slug }: { kind: SubjectKind; id: string; title: string; slug?: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const [origin] = useState(() => (typeof window === 'undefined' ? '' : window.location.origin));
  const text = `${title} ${origin}${subjectHref(kind, id, slug)}`;
  return (
    <p className="flex flex-wrap gap-x-4">
      <a className="flex min-h-12 items-center font-semibold text-teal-700 underline" href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">{t('community.shareWhatsapp')}</a>
      <a className="flex min-h-12 items-center font-semibold text-teal-700 underline" href={`${publicApiUrl()}/v1/public/share-cards/${kind}/${id}?lang=${lang}`} target="_blank" rel="noreferrer">{t('community.shareCard')}</a>
    </p>
  );
}

/** Helpful, save, share, and the public questions under one post, arrival or story. */
export function Discussion({ kind, id, title, slug }: { kind: SubjectKind; id: string; title: string; slug?: string }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const qc = useQueryClient();
  const [body, setBody] = useState('');
  const key = ['community', kind, id, signedIn];
  const path = { subject_kind: kind, subject_id: id };
  const data = useQuery({ queryKey: key, retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/public/community/{subject_kind}/{subject_id}', { params: { path } })) });
  const refresh = () => qc.invalidateQueries({ queryKey: ['community', kind, id] });
  const mark = useMutation({
    mutationFn: async (v: { kind: 'saved' | 'helpful'; on: boolean }) => {
      const params = { path: { ...path, kind: v.kind } };
      const r = v.on ? await auth.client.PUT('/v1/me/marks/{kind}/{subject_kind}/{subject_id}', { params }) : await auth.client.DELETE('/v1/me/marks/{kind}/{subject_kind}/{subject_id}', { params });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: refresh,
  });
  const ask = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/community/{subject_kind}/{subject_id}/questions', { params: { path, header: { 'Idempotency-Key': newKey() } }, body: { body } })),
    onSuccess: () => { setBody(''); return refresh(); },
  });
  const act = useMutation({
    mutationFn: async (v: { id: string; what: 'block' | 'delete' }) => {
      const params = { path: { question_id: v.id } };
      const r = v.what === 'block' ? await auth.client.POST('/v1/me/blocks/{question_id}', { params }) : await auth.client.DELETE('/v1/me/questions/{question_id}', { params });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: refresh,
  });
  const c = data.data;
  if (!c) return null; // switched off, or nothing to discuss
  return (
    <section aria-label={t('community.questions')} className="space-y-3">
      {signedIn ? (
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" aria-pressed={c.helpful_by_me} onClick={() => mark.mutate({ kind: 'helpful', on: !c.helpful_by_me })}>{t('community.helpful', { count: c.helpful })}</Button>
          {kind === 'arrival' ? null : <Button variant="secondary" aria-pressed={c.saved_by_me} onClick={() => mark.mutate({ kind: 'saved', on: !c.saved_by_me })}>{t(c.saved_by_me ? 'community.saved' : 'community.save')}</Button>}
        </div>
      ) : null}
      <ShareLinks kind={kind} id={id} title={title} {...(slug ? { slug } : {})} />
      <h2 className="text-lg font-semibold">{t('community.questions')}</h2>
      <p className="text-sm text-gray-600">{t('community.questionsHint')}</p>
      {c.questions.length === 0 ? <p className="text-sm text-gray-600">{t('community.noQuestions')}</p> : null}
      <ul className="space-y-3">
        {c.questions.map((q) => (
          <li key={q.id} className="rk-card space-y-2">
            <p className="whitespace-pre-wrap font-semibold">{q.body}</p>
            {q.answer ? (
              <div className="border-l-4 border-gold-500 pl-3">
                <p className="text-sm text-gray-600">{t('community.shopAnswer')}</p>
                <p className="whitespace-pre-wrap">{q.answer.body}</p>
                {signedIn && !q.mine ? <ReportButton kind="answer" id={q.id} text={t('community.reportAnswer')} /> : null}
              </div>
            ) : <p className="text-sm text-gray-600">{t('community.waiting')}</p>}
            {q.mine ? <Button variant="ghost" onClick={() => act.mutate({ id: q.id, what: 'delete' })}>{t('community.delete')}</Button> : null}
            {signedIn && !q.mine ? (
              <div className="flex flex-wrap gap-2">
                <ReportButton kind="question" id={q.id} />
                <Button variant="ghost" onClick={() => act.mutate({ id: q.id, what: 'block' })}>{t('community.block')}</Button>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
      <Problem error={ask.error ?? mark.error ?? act.error} />
      {signedIn ? (
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); ask.mutate(); }}>
          <label className={label}>{t('community.ask')}
            <textarea className={input} rows={3} maxLength={400} value={body} onChange={(e) => setBody(e.target.value)} />
          </label>
          <Button type="submit" loading={ask.isPending} disabled={body.trim().length < 3}>{t('community.send')}</Button>
        </form>
      ) : (
        <Link href={`/login?next=${encodeURIComponent(subjectHref(kind, id, slug))}`} className="flex min-h-12 items-center font-semibold text-teal-700 underline">{t('community.signIn')}</Link>
      )}
    </section>
  );
}
