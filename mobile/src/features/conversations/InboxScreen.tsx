import { useInfiniteQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { RefreshControl, ScrollView, Text } from 'react-native';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, EmptyState, Loading, Muted, RetryBlock, useTheme } from '@/ui';
import { useConversationApi } from './api';
import { threadPath, type Side } from './model';

export function InboxScreen({ side }: { side: Side }) {
  const { t } = useI18n();
  const th = useTheme();
  const router = useRouter();
  const api = useConversationApi(side);
  const list = useInfiniteQuery({
    queryKey: ['chat', side.businessId ?? 'me', 'list'],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => api.list(pageParam),
    getNextPageParam: (l) => l.next_cursor ?? null,
    refetchInterval: 30_000,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView
      style={{ backgroundColor: th.surface }}
      contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
      refreshControl={<RefreshControl refreshing={list.isRefetching} onRefresh={() => void list.refetch()} />}
    >
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={t('chat.empty')} /> : null}
      {items.map((c) => (
        <Card key={c.id} label={`${c.title} · ${c.item}`} onPress={() => push(router, threadPath(side, c.id))} testID={`conversation-${c.id}`}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{`${c.title} · ${c.item}`}</Text>
          {c.unread > 0 ? <Text style={{ color: th.primary, fontWeight: '700' }}>{t('chat.unreadN', { count: c.unread })}</Text> : null}
          <Text numberOfLines={1} style={{ color: th.text, fontWeight: c.unread > 0 ? '700' : '400' }}>{c.last_message ?? t('chat.photoOnly')}</Text>
          <Muted>{[c.district_name, c.needs_reply && c.can_write && side.businessId ? t('chat.needsReply') : null, c.can_write ? null : t('chat.isClosed')].filter(Boolean).join(' · ')}</Muted>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}
