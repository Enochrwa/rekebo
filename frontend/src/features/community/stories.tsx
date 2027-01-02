'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Hills } from '@/components/ui/hills';
import { useAuthManager } from '@/features/auth/auth-provider';
import { Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';
import type { Story } from './api';
import { Compare } from './compare';
import { Discussion } from './discuss';
import { Pair } from './pair';

function StoryCard({ story, link }: { story: Story; link: boolean }) {
  const t = useTranslations() as unknown as T;
  const Title = link ? 'h2' : 'h1';
  return (
    <article className="rk-card space-y-3">
      {link ? (
        <Pair before={story.before} after={story.after} labels={[t('community.before'), t('community.after')]} />
      ) : (
        <Compare before={story.before} after={story.after} labels={[t('community.before'), t('community.after')]} hint={t('community.compare')} />
      )}
      <Title className="font-semibold" lang={story.lang}>
        {link ? <Link href={`/stories/${story.id}`} className="underline">{story.title}</Link> : story.title}
      </Title>
      {story.body ? <p className="whitespace-pre-wrap" lang={story.lang}>{story.body}</p> : null}
      <p className="text-sm text-gray-600">
        <Link href={`/${story.shop.slug}`} prefetch={false} className="font-semibold underline">{story.shop.name}</Link>
        {`, ${story.category_name}`}
      </p>
    </article>
  );
}

export function StoryList() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const [kind, setKind] = useState<string | null>(null);
  const kinds = useQuery({ queryKey: ['story-categories', lang], queryFn: async () => unwrap(await auth.client.GET('/v1/public/story-categories', { params: { query: { lang: lang as 'en' } } })) });
  const list = useInfiniteQuery({
    queryKey: ['stories', lang, kind],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/public/stories', { params: { query: { lang: lang as 'en', ...(kind ? { category_id: kind } : {}), ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <div className="space-y-5">
      <Hills seed="stories" className="aspect-[5/1]" />
      <h1 className="font-bold">{t('community.stories')}</h1>
      <p className="text-gray-600">{t('community.storiesIntro')}</p>
      {(kinds.data?.items.length ?? 0) > 1 ? (
        <div role="group" aria-label={t('community.kinds')} className="flex flex-wrap gap-2">
          {[{ id: null, name: t('community.allKinds') }, ...kinds.data!.items].map((k) => (
            <button key={k.id ?? 'all'} type="button" className="rk-choice" aria-pressed={kind === k.id} onClick={() => setKind(k.id)}>{k.name}</button>
          ))}
        </div>
      ) : null}
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <p>{t('community.storiesEmpty')}</p> : null}
      {items.map((s) => <StoryCard key={s.id} story={s} link />)}
      {list.hasNextPage ? <Button variant="secondary" loading={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>{t('community.more')}</Button> : null}
    </div>
  );
}

export function StoryDetail({ id }: { id: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const story = useQuery({ queryKey: ['story', id, lang], retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/public/stories/{story_id}', { params: { path: { story_id: id }, query: { lang: lang as 'en' } } })) });
  const s = story.data;
  return (
    <div className="space-y-5">
      <Problem error={story.error} />
      {s ? <><StoryCard story={s} link={false} /><Discussion kind="story" id={s.id} title={s.title} /></> : null}
      <Link href="/stories" className="flex min-h-12 items-center underline">{t('community.all')}</Link>
    </div>
  );
}
