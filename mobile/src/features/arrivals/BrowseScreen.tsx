import { useInfiniteQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { leafCategories, useCategories } from '@/features/find/queries';
import type { Lang } from '@/features/social/FeedScreen';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Chip, EmptyState, Loading, RetryBlock, TextField, useTheme } from '@/ui';
import { ArrivalCard } from './ArrivalCard';
import { CONDITIONS, type Condition } from './model';

export function BrowseScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const lang = locale as Lang;
  const [upcoming, setUpcoming] = useState(false);
  const [category, setCategory] = useState<string | null>(null);
  const [condition, setCondition] = useState<Condition | null>(null);
  const [q, setQ] = useState('');
  const categories = useCategories();
  const choices = leafCategories(categories.data).filter((c) => c.kind === 'device' || c.kind === 'product');
  const term = q.trim().length >= 2 ? q.trim() : '';
  const list = useInfiniteQuery({
    queryKey: ['arrivals', lang, upcoming, category, condition, term],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      call(auth.client.GET('/v1/public/arrivals', {
        params: { query: { lang, upcoming, ...(category ? { category_id: category } : {}), ...(condition ? { condition } : {}), ...(term ? { q: term } : {}), ...(pageParam ? { cursor: pageParam } : {}) } },
      })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const row = { flexDirection: 'row', flexWrap: 'wrap', gap: 8 } as const;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Button title={t('arrivals.mineTitle')} variant="secondary" onPress={() => push(router, '/arrivals/mine')} testID="arrivals-mine" />
      <View style={row}>
        <Chip label={t('arrivals.onSale')} selected={!upcoming} onPress={() => setUpcoming(false)} testID="arrivals-on-sale" />
        <Chip label={t('arrivals.upcoming')} selected={upcoming} onPress={() => setUpcoming(true)} testID="arrivals-upcoming" />
      </View>
      <TextField label={t('arrivals.search')} value={q} maxLength={60} onChangeText={setQ} testID="arrivals-search" />
      <View style={row}>
        {choices.map((c) => <Chip key={c.id} label={c.name} selected={category === c.id} onPress={() => setCategory(category === c.id ? null : c.id)} />)}
      </View>
      <View style={row}>
        {CONDITIONS.map((c) => <Chip key={c} label={t(`arrivals.condition.${c}`)} selected={condition === c} onPress={() => setCondition(condition === c ? null : c)} />)}
      </View>
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={items.length > 0} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={t('arrivals.empty')} /> : null}
      {items.map((a) => <ArrivalCard key={a.id} item={a} />)}
      {list.hasNextPage ? <Button variant="secondary" title={t('arrivals.loadMore')} loading={list.isFetchingNextPage} onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}
