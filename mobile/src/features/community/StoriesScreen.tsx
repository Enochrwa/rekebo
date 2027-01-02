import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import type { Lang } from '@/features/social/FeedScreen';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, Chip, Heading, Loading, Muted, RetryBlock, useTheme, Hills } from '@/ui';
import { Compare } from './Compare';
import { Discussion } from './Discussion';
import { Pair } from './Pair';

export function StoriesScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const lang = locale as Lang;
  const [kind, setKind] = useState<string | null>(null);
  const kinds = useQuery({ queryKey: ['story-categories', lang], retry: false, queryFn: () => call(auth.client.GET('/v1/public/story-categories', { params: { query: { lang } } })) });
  const list = useInfiniteQuery({
    queryKey: ['stories', lang, kind],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/public/stories', { params: { query: { lang, ...(kind ? { category_id: kind } : {}), ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 48 }}>
      <Hills seed="stories" height={72} />
      <Heading>{t('community.stories')}</Heading>
      <Muted>{t('community.storiesIntro')}</Muted>
      {(kinds.data?.items.length ?? 0) > 1 ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {[{ id: null, name: t('community.allKinds') }, ...(kinds.data?.items ?? [])].map((k) => (
            <Chip key={k.id ?? 'all'} label={k.name} selected={kind === k.id} onPress={() => setKind(k.id)} testID={`kind-${k.id ?? 'all'}`} />
          ))}
        </View>
      ) : null}
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <Muted>{t('community.storiesEmpty')}</Muted> : null}
      {items.map((s) => (
        <Card key={s.id} label={s.title} onPress={() => push(router, `/stories/${s.id}`)} testID={`story-${s.id}`}>
          <Pair before={s.before} after={s.after} />
          <Text style={{ color: th.text, fontWeight: '600' }}>{s.title}</Text>
          <Muted>{`${s.shop.name}, ${s.category_name}`}</Muted>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('community.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

export function StoryScreen({ id }: { id: string }) {
  const { locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const lang = locale as Lang;
  const story = useQuery({ queryKey: ['story', id, lang], retry: false, queryFn: () => call(auth.client.GET('/v1/public/stories/{story_id}', { params: { path: { story_id: id }, query: { lang } } })) });
  const s = story.data;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      {story.isPending ? <Loading /> : null}
      {story.isError ? <RetryBlock error={story.error} onRetry={() => void story.refetch()} /> : null}
      {s ? (
        <>
          <Compare before={s.before} after={s.after} />
          <Heading>{s.title}</Heading>
          {s.body ? <Text style={{ color: th.text }}>{s.body}</Text> : null}
          <Button title={s.shop.name} variant="secondary" onPress={() => push(router, `/s/${s.shop.slug}`)} testID="story-shop" />
          <Discussion kind="story" id={s.id} title={s.title} />
        </>
      ) : null}
    </ScrollView>
  );
}
