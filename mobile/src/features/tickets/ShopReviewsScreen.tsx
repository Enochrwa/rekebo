import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';
import { Stars } from './CustomerRepair';

export function ShopReviewsScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [replying, setReplying] = useState<string | null>(null);
  const [text, setText] = useState('');
  const key = ['shop-reviews', businessId, locale];
  const list = useInfiniteQuery({
    queryKey: key,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/reviews', { params: { path: { business_id: businessId }, query: pageParam ? { cursor: pageParam } : {} } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const reply = useMutation({
    mutationFn: (id: string) => call(auth.client.POST('/v1/businesses/{business_id}/reviews/{review_id}/reply', { params: { path: { business_id: businessId, review_id: id } }, body: { text: text.trim() } })),
    onSuccess: async () => { setReplying(null); setText(''); await qc.invalidateQueries({ queryKey: key }); },
  });
  if (list.isLoading) return <Loading />;
  if (list.isError && !list.data) return <RetryBlock error={list.error} onRetry={() => void list.refetch()} />;
  const first = list.data?.pages[0];
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} refreshControl={<RefreshControl refreshing={list.isRefetching} onRefresh={() => void list.refetch()} />}>
      <Heading>{t('reviews.title')}</Heading>
      {first?.summary.average ? <Muted>{t('reviews.summary', { avg: first.summary.average.toFixed(1), count: first.summary.count })}</Muted> : null}
      {items.length === 0 ? <EmptyState title={t('reviews.none')} /> : null}
      {items.map((r) => (
        <Card key={r.id} testID={`review-${r.id}`}>
          <View style={{ gap: 6 }}>
            <Stars value={r.rating} />
            {r.body ? <Text style={{ color: th.text }}>{r.body}</Text> : null}
            {r.status === 'hidden' ? <Muted>{t('reviews.hidden')}</Muted> : null}
            {r.reply_text ? <Muted>{`${t('reviews.replyLabel')}: ${r.reply_text}`}</Muted> : r.status === 'published' ? (
              replying === r.id ? (
                <>
                  <Muted>{t('reviews.replyHelp')}</Muted>
                  <TextField label={t('reviews.reply')} value={text} onChangeText={setText} multiline maxLength={400} />
                  <Button title={t('reviews.reply')} disabled={text.trim().length < 2} loading={reply.isPending} onPress={() => reply.mutate(r.id)} testID="send-reply" />
                </>
              ) : <Button title={t('reviews.reply')} variant="secondary" onPress={() => { setReplying(r.id); setText(''); }} />
            ) : null}
          </View>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
      {reply.isError ? <ErrorBanner error={reply.error} /> : null}
    </ScrollView>
  );
}
