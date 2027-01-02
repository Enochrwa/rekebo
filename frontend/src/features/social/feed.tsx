'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { Discussion } from '@/features/community/discuss';
import { input, label, Problem } from '@/features/parts/common';
import type { T } from './api';
import { FeedCard } from './post-card';

/** Opened on request, so a feed of twenty posts does not ask the server twenty times. */
function Talk({ id, title, slug }: { id: string; title: string; slug: string }) {
  const t = useTranslations() as unknown as T;
  const [open, setOpen] = useState(false);
  return open ? <Discussion kind="post" id={id} title={title} slug={slug} /> : <Button variant="ghost" onClick={() => setOpen(true)}>{t('community.questions')}</Button>;
}

const REASONS = ['spam', 'scam', 'offensive', 'not_true', 'other'] as const;

function Report({ postId }: { postId: string }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [reason, setReason] = useState<(typeof REASONS)[number]>('spam');
  const send = useMutation({
    mutationFn: async () => {
      const r = await auth.client.POST('/v1/posts/{post_id}/reports', { params: { path: { post_id: postId } }, body: { reason } });
      if (!r.response.ok) unwrap(r);
    },
  });
  return (
    <details className="text-sm">
      <summary className="min-h-12 cursor-pointer py-3 text-gray-600">{t('social.report')}</summary>
      {send.isSuccess ? <p role="status">{t('social.reportSent')}</p> : (
        <div className="space-y-2">
          <label className={label}>{t('social.report')}
            <select className={input} value={reason} onChange={(e) => setReason(e.target.value as typeof reason)}>
              {REASONS.map((r) => <option key={r} value={r}>{t(`social.reason.${r}`)}</option>)}
            </select>
          </label>
          <Problem error={send.error} />
          <Button variant="secondary" loading={send.isPending} onClick={() => send.mutate()}>{t('social.reportSend')}</Button>
        </div>
      )}
    </details>
  );
}

export function Feed() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const feed = useInfiniteQuery({
    queryKey: ['feed', lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/me/feed', { params: { query: { lang: lang as 'en', ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = feed.data?.pages.flatMap((p) => p.items) ?? [];
  const following = feed.data?.pages[0]?.following ?? 0;
  return (
    <section className="space-y-4">
      <h1 className="rk-title">{t('social.feedTitle')}</h1>
      <p className="flex gap-4 text-sm">
        <Link href="/me/following" className="text-teal-700 underline">{t('social.manage')}</Link>
        <Link href="/me/offers" className="text-teal-700 underline">{t('social.offersLink')}</Link>
      </p>
      <Problem error={feed.error} />
      {feed.isPending ? <p role="status" aria-busy="true">…</p> : null}
      {feed.isSuccess && items.length === 0 ? (
        <div className="space-y-3">
          <p>{t(following ? 'social.feedEmptyQuiet' : 'social.feedEmptyNone')}</p>
          {following ? null : <Link href="/find" className="underline">{t('social.find')}</Link>}
        </div>
      ) : null}
      <ul className="space-y-4">
        {items.map((item) => (
          <li key={`${item.type}-${item.id}`}>
            <FeedCard item={item}>{item.post ? <><Talk id={item.id} title={item.post.body.slice(0, 80)} slug={item.shop.slug} /><Report postId={item.id} /></> : null}</FeedCard>
          </li>
        ))}
      </ul>
      {feed.hasNextPage ? <Button variant="secondary" loading={feed.isFetchingNextPage} onClick={() => void feed.fetchNextPage()}>{t('social.loadMore')}</Button> : null}
    </section>
  );
}
