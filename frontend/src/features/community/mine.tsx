'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';
import { subjectHref, type OwnStory } from './api';
import { Pair } from './pair';

/** The customer's decision: exactly what would be published, the words they agree to, yes or no. */
export function ConsentCard({ story, onDone }: { story: OwnStory; onDone: () => unknown }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const decide = useMutation({
    mutationFn: async (approve: boolean) => unwrap(await auth.client.POST('/v1/me/stories/{story_id}/consent', { params: { path: { story_id: story.id } }, body: { approve, version: story.consent_version, content_hash: story.content_hash, lang: lang as 'en' } })),
    onSuccess: onDone,
  });
  const withdraw = useMutation({
    mutationFn: async () => {
      const r = await auth.client.DELETE('/v1/me/stories/{story_id}/consent', { params: { path: { story_id: story.id } } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: onDone,
  });
  return (
    <article className="rk-card space-y-3">
      <p className="text-sm text-gray-600">{`${story.shop_name}: ${t(`community.status.${story.status}`)}`}</p>
      {story.before && story.after ? <Pair before={story.before} after={story.after} labels={[t('community.before'), t('community.after')]} /> : null}
      <h3 className="font-semibold" lang={story.lang}>{story.title}</h3>
      {story.body ? <p className="whitespace-pre-wrap" lang={story.lang}>{story.body}</p> : null}
      <Problem error={decide.error ?? withdraw.error} />
      {story.status === 'awaiting_consent' ? (
        <>
          <p className="border-l-4 border-gold-500 pl-3 text-sm">{story.consent_text}</p>
          <Button loading={decide.isPending} onClick={() => decide.mutate(true)}>{t('community.agree')}</Button>
          <Button variant="secondary" onClick={() => decide.mutate(false)}>{t('community.decline')}</Button>
        </>
      ) : null}
      {story.status === 'published' || story.status === 'hidden' ? <Button variant="danger" loading={withdraw.isPending} onClick={() => withdraw.mutate()}>{t('community.withdraw')}</Button> : null}
    </article>
  );
}

export function MyCommunity() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ['me', 'community'] });
  const stories = useQuery({ queryKey: ['me', 'community', 'stories', lang], queryFn: async () => unwrap(await auth.client.GET('/v1/me/stories', { params: { query: { lang: lang as 'en' } } })) });
  const saved = useQuery({ queryKey: ['me', 'community', 'saved'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/saved', { params: { query: { lang: lang as 'en' } } })) });
  const questions = useQuery({ queryKey: ['me', 'community', 'questions'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/questions', {})) });
  const blocks = useQuery({ queryKey: ['me', 'community', 'blocks'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/blocks')) });
  const remove = useMutation({
    mutationFn: async (v: { what: 'question' | 'block'; id: string }) => {
      const r = v.what === 'question'
        ? await auth.client.DELETE('/v1/me/questions/{question_id}', { params: { path: { question_id: v.id } } })
        : await auth.client.DELETE('/v1/me/blocks/{block_id}', { params: { path: { block_id: v.id } } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: refresh,
  });
  return (
    <div className="space-y-8">
      <h1 className="font-bold">{t('community.mineTitle')}</h1>
      <Problem error={stories.error ?? saved.error ?? questions.error ?? remove.error} />
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">{t('community.consentTitle')}</h2>
        {stories.data?.items.length === 0 ? <p className="text-gray-600">{t('community.consentEmpty')}</p> : null}
        {stories.data?.items.map((s) => <ConsentCard key={s.id} story={s} onDone={refresh} />)}
      </section>
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">{t('community.savedTitle')}</h2>
        {saved.data?.items.length === 0 ? <p className="text-gray-600">{t('community.savedEmpty')}</p> : null}
        <ul>{saved.data?.items.map((s) => <li key={s.subject_id}><Link className="flex min-h-12 items-center underline" href={subjectHref(s.subject_kind, s.subject_id, s.shop_slug)}>{`${s.title} (${s.shop_name})`}</Link></li>)}</ul>
      </section>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">{t('community.myQuestions')}</h2>
        {questions.data?.items.map((q) => (
          <div key={q.id} className="rk-card space-y-1">
            <Link className="text-sm underline" href={subjectHref(q.subject_kind, q.subject_id)}>{q.subject_title}</Link>
            <p className="font-semibold">{q.body}</p>
            <p>{q.answer ? q.answer.body : t('community.waiting')}</p>
            <Button variant="ghost" onClick={() => remove.mutate({ what: 'question', id: q.id })}>{t('community.delete')}</Button>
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
