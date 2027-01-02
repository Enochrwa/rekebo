'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { input, label, Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';
import { newKey, type Thread } from './api';
import { Pair } from './pair';

type Candidate = components['schemas']['CandidateOut'];

function NewStory({ businessId, candidate, onDone }: { businessId: string; candidate: Candidate; onDone: () => unknown }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const [before, setBefore] = useState(candidate.photos[0]?.id ?? '');
  const [after, setAfter] = useState(candidate.photos.at(-1)?.id ?? '');
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const send = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/stories', { params: { path: { business_id: businessId }, header: { 'Idempotency-Key': newKey() } }, body: { ticket_id: candidate.ticket_id, before_photo_id: before, after_photo_id: after, title, body, lang: lang as 'en' } })),
    onSuccess: onDone,
  });
  const chooser = (value: string, set: (id: string) => void, name: string) => (
    <fieldset>
      <legend className={label}>{name}</legend>
      <div className="flex gap-2 overflow-x-auto py-1">
        {candidate.photos.map((p) => (
          <label key={p.id} className={`shrink-0 border-4 ${value === p.id ? 'border-gold-500' : 'border-transparent'}`}>
            <input type="radio" className="sr-only" checked={value === p.id} onChange={() => set(p.id)} />
            <img src={p.photo.url} alt={`${name}: ${p.stage}`} className="h-24 w-24 object-cover" />
          </label>
        ))}
      </div>
    </fieldset>
  );
  return (
    <form className="rk-card space-y-3" onSubmit={(e) => { e.preventDefault(); send.mutate(); }}>
      <h3 className="font-semibold">{`${t('community.repair')} ${candidate.code}, ${candidate.category_name}`}</h3>
      {chooser(before, setBefore, t('community.before'))}
      {chooser(after, setAfter, t('community.after'))}
      <label className={label}>{t('community.titleField')}<input className={input} maxLength={100} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label className={label}>{t('community.bodyField')}<textarea className={input} rows={3} maxLength={600} value={body} onChange={(e) => setBody(e.target.value)} /></label>
      <Problem error={send.error} />
      <Button type="submit" loading={send.isPending} disabled={title.trim().length < 3 || before === after}>{t('community.askCustomer')}</Button>
    </form>
  );
}

function Question({ businessId, thread, manage, onDone }: { businessId: string; thread: Thread; manage: boolean; onDone: () => unknown }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [body, setBody] = useState(thread.answer?.body ?? '');
  const act = useMutation({
    mutationFn: async (what: 'answer' | 'block') => {
      const path = { business_id: businessId, question_id: thread.id };
      const r = what === 'answer'
        ? await auth.client.PUT('/v1/businesses/{business_id}/questions/{question_id}/answer', { params: { path }, body: { body } })
        : await auth.client.POST('/v1/businesses/{business_id}/blocks/{question_id}', { params: { path } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: onDone,
  });
  return (
    <div className="rk-card space-y-2">
      <p className="text-sm text-gray-600">{thread.subject_title}</p>
      <p className="font-semibold">{thread.body}</p>
      <Problem error={act.error} />
      {manage ? (
        <>
          <label className={label}>{t('community.answer')}<textarea className={input} rows={2} maxLength={600} value={body} onChange={(e) => setBody(e.target.value)} /></label>
          <Button disabled={body.trim().length < 2} loading={act.isPending} onClick={() => act.mutate('answer')}>{t('community.publishAnswer')}</Button>
          <Button variant="ghost" onClick={() => act.mutate('block')}>{t('community.blockAsker')}</Button>
        </>
      ) : <p>{thread.answer?.body ?? t('community.waiting')}</p>}
    </div>
  );
}

export function ShopCommunity({ businessId, manage }: { businessId: string; manage: boolean }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId };
  const key = ['shop', businessId, 'community'];
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const summary = useQuery({ queryKey: [...key, 'summary'], queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/community-summary', { params: { path } })) });
  const questions = useQuery({ queryKey: [...key, 'questions'], queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/questions', { params: { path } })) });
  const stories = useQuery({ queryKey: [...key, 'stories', lang], queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/stories', { params: { path, query: { lang: lang as 'en' } } })) });
  const candidates = useQuery({ queryKey: [...key, 'candidates', lang], enabled: manage, queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/story-candidates', { params: { path, query: { lang: lang as 'en' } } })) });
  const blocks = useQuery({ queryKey: [...key, 'blocks'], enabled: manage, queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/blocks', { params: { path } })) });
  const remove = useMutation({
    mutationFn: async (v: { what: 'story' | 'block'; id: string }) => {
      const r = v.what === 'story'
        ? await auth.client.DELETE('/v1/businesses/{business_id}/stories/{story_id}', { params: { path: { ...path, story_id: v.id } } })
        : await auth.client.DELETE('/v1/businesses/{business_id}/blocks/{block_id}', { params: { path: { ...path, block_id: v.id } } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: refresh,
  });
  return (
    <div className="space-y-8">
      <h1 className="font-bold">{t('community.shopTitle')}</h1>
      <Problem error={summary.error ?? questions.error ?? stories.error ?? candidates.error ?? remove.error} />
      {summary.data ? (
        <dl className="rk-patches">
          {([
            ['pulseQuestions', summary.data.unanswered, true],
            ['pulseConsent', summary.data.awaiting_consent, false],
            ['pulseStories', summary.data.published_stories, false],
            ['pulseViews', summary.data.story_views, false],
            ['pulseHelpful', summary.data.helpful, false],
          ] as const).map(([name, n, mine]) => (
            <div key={name} className="rk-patch" data-waiting={mine && n > 0}>
              <dt>{t(`community.${name}`)}</dt>
              <dd>{n}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">{t('community.toAnswer')}</h2>
        {questions.data?.items.length === 0 ? <p className="text-gray-600">{t('community.noQuestions')}</p> : null}
        {questions.data?.items.map((q) => <Question key={q.id} businessId={businessId} thread={q} manage={manage} onDone={refresh} />)}
      </section>
      {manage ? (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold">{t('community.newStory')}</h2>
          <p className="text-sm text-gray-600">{t('community.newStoryHint')}</p>
          {candidates.data && !candidates.data.can_publish ? <p>{t('community.needVerified')}</p> : null}
          {candidates.data?.items.length === 0 ? <p className="text-gray-600">{t('community.noCandidates')}</p> : null}
          {candidates.data?.can_publish ? candidates.data.items.map((c) => <NewStory key={c.ticket_id} businessId={businessId} candidate={c} onDone={refresh} />) : null}
        </section>
      ) : null}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">{t('community.shopStories')}</h2>
        {stories.data?.items.map((s) => (
          <div key={s.id} className="rk-card space-y-2">
            {s.before && s.after ? <Pair before={s.before} after={s.after} labels={[t('community.before'), t('community.after')]} /> : null}
            <p className="font-semibold">{s.title}</p>
            <p className="text-sm text-gray-600">{`${t(`community.status.${s.status}`)}. ${t('community.views', { count: s.views })}. ${t('community.helpful', { count: s.helpful })}`}</p>
            {manage ? <Button variant="ghost" onClick={() => remove.mutate({ what: 'story', id: s.id })}>{t('community.delete')}</Button> : null}
          </div>
        ))}
      </section>
      {blocks.data?.items.length ? (
        <section className="space-y-2">
          <h2 className="text-lg font-semibold">{t('community.blocked')}</h2>
          {blocks.data.items.map((b) => <p key={b.id} className="flex items-center justify-between gap-2"><span>{b.note}</span><Button variant="secondary" onClick={() => remove.mutate({ what: 'block', id: b.id })}>{t('community.unblock')}</Button></p>)}
        </section>
      ) : null}
    </div>
  );
}
