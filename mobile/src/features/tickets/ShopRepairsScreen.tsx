import { useInfiniteQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, Chip, EmptyState, Heading, Loading, RetryBlock, useTheme } from '@/ui';
import { money } from '@/features/quotes/model';
import { ProgressBar } from './ProgressBar';

const FILTERS = ['active', 'ready', 'done', 'all'] as const;

export function ShopRepairsScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('active');
  const list = useInfiniteQuery({
    queryKey: ['shop-tickets', businessId, filter, locale],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      call(auth.client.GET('/v1/businesses/{business_id}/tickets', { params: { path: { business_id: businessId }, query: { lang: locale, filter, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
    refetchInterval: 30_000,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} refreshControl={<RefreshControl refreshing={list.isRefetching} onRefresh={() => void list.refetch()} />}>
      <Heading>{t('repairs.title')}</Heading>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {FILTERS.map((f) => <Chip key={f} label={t(`repairs.filters.${f}`)} selected={f === filter} onPress={() => setFilter(f)} testID={`filter-${f}`} />)}
      </View>
      {list.isLoading ? <Loading /> : list.isError && !list.data ? <RetryBlock error={list.error} onRetry={() => void list.refetch()} /> : null}
      {!list.isLoading && !list.isError && items.length === 0 ? <EmptyState title={t('repairs.emptyShop')} /> : null}
      {items.map((x) => (
        <Card key={x.id} testID={`repair-${x.id}`}>
          <View style={{ gap: 10 }}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
              <Text style={{ color: th.text, fontWeight: '700', fontSize: 18, flexShrink: 1 }}>{x.item}</Text>
              <Text style={{ color: th.text, fontWeight: '700' }}>{money(x.total_amount, x.currency)}</Text>
            </View>
            <View style={{ alignSelf: 'flex-start', paddingHorizontal: 12, paddingVertical: 4, borderRadius: 999, backgroundColor: x.status === 'ready' ? th.fill : th.muted }}>
              <Text style={{ color: x.status === 'ready' ? th.onPrimary : th.text, fontWeight: '600' }}>{t(`repairs.status.${x.status}`)}</Text>
            </View>
            {x.overdue ? <Text style={{ color: th.danger, fontWeight: '600' }}>{t('repairs.overdue')}</Text> : null}
            <ProgressBar status={x.status} />
            <Button title={t('repairs.open')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/repair?ticketId=${x.id}`)} />
          </View>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}
