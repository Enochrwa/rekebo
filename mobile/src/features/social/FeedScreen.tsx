import type { components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, ScrollView, Text, View } from 'react-native';
import { Discussion } from '@/features/community/Discussion';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, Chip, EmptyState, ErrorBanner, Loading, Muted, RetryBlock, useTheme } from '@/ui';

export type Post = components['schemas']['PostOut'];
type Item = components['schemas']['FeedItemOut'];
export type Lang = 'rw' | 'en' | 'fr';
const REASONS = ['spam', 'scam', 'offensive', 'not_true', 'other'] as const;

export function Photos({ photos }: { photos: Post['photos'] }) {
  return photos.length ? (
    <ScrollView horizontal contentContainerStyle={{ gap: 8 }}>
      {photos.map((p) => {
        const url = (p.variants['w480'] as { url?: string } | undefined)?.url;
        return url ? <Image key={p.id} source={{ uri: url }} accessibilityIgnoresInvertColors style={{ width: 200, height: 150, borderRadius: 8 }} /> : null;
      })}
    </ScrollView>
  ) : null;
}

function Report({ postId }: { postId: string }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const [open, setOpen] = useState(false);
  const send = useMutation({
    mutationFn: (reason: (typeof REASONS)[number]) =>
      call<unknown>(auth.client.POST('/v1/posts/{post_id}/reports', { params: { path: { post_id: postId } }, body: { reason } })),
  });
  if (send.isSuccess) return <Muted>{t('social.reportSent')}</Muted>;
  if (!open) return <Button title={t('social.report')} variant="ghost" onPress={() => setOpen(true)} testID={`report-${postId}`} />;
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {REASONS.map((r) => <Chip key={r} label={t(`social.reason.${r}`)} selected={false} onPress={() => send.mutate(r)} />)}
      {send.isError ? <ErrorBanner error={send.error} /> : null}
    </View>
  );
}

/** Opened on request, so a long feed does not ask the server once per post. */
function Talk({ id, title }: { id: string; title: string }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  return open ? <Discussion kind="post" id={id} title={title} /> : <Button title={t('community.questions')} variant="ghost" onPress={() => setOpen(true)} testID={`talk-${id}`} />;
}

function FeedCard({ item }: { item: Item }) {
  const { t } = useI18n();
  const th = useTheme();
  const router = useRouter();
  const post = item.post;
  const about = post?.model_name ?? post?.category_name;
  return (
    <Card testID={`feed-${item.id}`}>
      <Button title={item.shop.name} variant="ghost" onPress={() => push(router, `/s/${item.shop.slug}`)} testID={`feed-shop-${item.id}`} />
      <Muted>{[t(post ? `social.${post.kind}` : 'social.listingLabel'), about, item.published_at.slice(0, 10)].filter(Boolean).join(' · ')}</Muted>
      <Text style={{ color: th.text, fontSize: 16 }}>{post ? post.body : item.title}</Text>
      <Photos photos={item.photos} />
      {post ? <Report postId={item.id} /> : <Button title={t('market.title')} variant="secondary" onPress={() => push(router, `/market/${item.id}`)} testID={`feed-listing-${item.id}`} />}
      {post ? <Talk id={item.id} title={post.body.slice(0, 80)} /> : null}
    </Card>
  );
}

export function FeedScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const lang = locale as Lang;
  const feed = useInfiniteQuery({
    queryKey: ['feed', lang],
    initialPageParam: null as string | null,
    gcTime: 24 * 3600 * 1000,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/me/feed', { params: { query: { lang, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = feed.data?.pages.flatMap((p) => p.items) ?? [];
  const following = feed.data?.pages[0]?.following ?? 0;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Button title={t('social.manage')} variant="secondary" onPress={() => push(router, '/feed/following')} testID="feed-manage" />
      <Button title={t('social.offersLink')} variant="ghost" onPress={() => push(router, '/feed/offers')} testID="feed-offers" />
      {feed.isPending ? <Loading /> : null}
      {feed.isError ? <RetryBlock error={feed.error} hasCache={items.length > 0} onRetry={() => void feed.refetch()} /> : null}
      {feed.isSuccess && items.length === 0 ? <EmptyState title={t(following ? 'social.feedEmptyQuiet' : 'social.feedEmptyNone')} /> : null}
      {items.map((i) => <FeedCard key={`${i.type}-${i.id}`} item={i} />)}
      {feed.hasNextPage ? <Button variant="secondary" title={t('social.loadMore')} loading={feed.isFetchingNextPage} onPress={() => void feed.fetchNextPage()} /> : null}
      {feed.isSuccess && !following ? <Banner>{t('social.find')}</Banner> : null}
    </ScrollView>
  );
}
