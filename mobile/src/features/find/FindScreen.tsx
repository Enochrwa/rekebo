import { useInfiniteQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { FlatList, RefreshControl, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { getPosition } from '@/lib/device';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { activeFilterCount, buildSearchQuery, emptyFilters, TIERS, type SearchFilters } from '@/lib/search';
import { Banner, Button, Chip, EmptyState, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';
import { leafCategories, useCategories, useDistricts } from './queries';
import { ShopCard } from './ShopCard';

export function FindScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const router = useRouter();
  const auth = useAuthManager();
  const [text, setText] = useState('');
  const [filters, setFilters] = useState<SearchFilters>(emptyFilters);
  const [showFilters, setShowFilters] = useState(false);
  const [geo, setGeo] = useState<'idle' | 'busy' | 'denied' | 'unavailable'>('idle');
  const districts = useDistricts();
  const categories = useCategories();

  const base = useMemo(() => buildSearchQuery(filters, locale), [filters, locale]);
  const search = useInfiniteQuery({
    queryKey: ['search', base],
    initialPageParam: null as string | null,
    gcTime: 24 * 3600 * 1000, // keep the last lists around for flaky connections
    queryFn: ({ pageParam }) =>
      call(auth.client.GET('/v1/public/search', { params: { query: pageParam ? { ...base, cursor: pageParam } : base } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const shops = useMemo(() => search.data?.pages.flatMap((p) => p.shops) ?? [], [search.data]);
  const patch = (p: Partial<SearchFilters>) => setFilters((f) => ({ ...f, ...p }));

  const nearMe = useCallback(async () => {
    if (filters.coords) {
      patch({ coords: null, sort: 'relevance' });
      setGeo('idle');
      return;
    }
    setGeo('busy');
    const res = await getPosition();
    if (res.ok) {
      patch({ coords: res.coords, sort: 'distance' });
      setGeo('idle');
    } else {
      setGeo(res.reason);
    }
  }, [filters.coords]);

  const header = (
    <View style={{ gap: 12, paddingBottom: 12 }}>
      <TextField
        label={t('mobile.find.searchLabel')}
        placeholder={t('mobile.find.searchPlaceholder')}
        value={text}
        onChangeText={setText}
        returnKeyType="search"
        maxLength={80}
        onSubmitEditing={() => patch({ q: text })}
      />
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <View style={{ flex: 1 }}><Button title={t('mobile.find.search')} onPress={() => patch({ q: text })} testID="search-go" /></View>
        <View style={{ flex: 1 }}>
          <Button
            variant="secondary"
            loading={geo === 'busy'}
            title={filters.coords ? t('mobile.find.nearMeOn') : t('mobile.find.nearMe')}
            onPress={() => void nearMe()}
            testID="near-me"
          />
        </View>
      </View>
      {geo === 'denied' ? <Banner>{t('mobile.find.locationDenied')}</Banner> : null}
      {geo === 'unavailable' ? <Banner>{t('mobile.find.locationUnavailable')}</Banner> : null}
      <Button
        variant="ghost"
        title={t('mobile.find.filters', { count: activeFilterCount(filters) })}
        onPress={() => setShowFilters((s) => !s)}
        testID="toggle-filters"
      />
      {showFilters ? (
        <View style={{ gap: 12 }}>
          <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.find.district')}</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            <Chip label={t('mobile.find.any')} selected={!filters.districtId} onPress={() => patch({ districtId: null })} />
            {(districts.data ?? []).map((d) => (
              <Chip key={d.id} label={d.name} selected={filters.districtId === d.id} onPress={() => patch({ districtId: d.id })} />
            ))}
          </View>
          <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.find.category')}</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            <Chip label={t('mobile.find.any')} selected={!filters.categoryId} onPress={() => patch({ categoryId: null })} />
            {leafCategories(categories.data).map((c) => (
              <Chip key={c.id} label={c.name} selected={filters.categoryId === c.id} onPress={() => patch({ categoryId: c.id })} />
            ))}
          </View>
          <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.find.minTier')}</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {TIERS.map((tier) => (
              <Chip key={tier} label={t(`mobile.tier.${tier}`)} selected={filters.minTier === tier} onPress={() => patch({ minTier: tier })} testID={`tier-${tier}`} />
            ))}
          </View>
          <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.find.sort')}</Text>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <Chip label={t('mobile.find.sortRelevance')} selected={filters.sort === 'relevance'} onPress={() => patch({ sort: 'relevance' })} />
            <Chip
              label={t('mobile.find.sortDistance')}
              selected={filters.sort === 'distance'}
              onPress={() => (filters.coords ? patch({ sort: 'distance' }) : void nearMe())}
            />
          </View>
          <Button variant="ghost" title={t('mobile.find.clear')} onPress={() => { setFilters(emptyFilters); setText(''); }} />
        </View>
      ) : null}
      {search.isError && shops.length > 0 ? <RetryBlock error={search.error} hasCache onRetry={() => void search.refetch()} /> : null}
    </View>
  );

  let empty = null;
  if (search.isPending) empty = <Loading />;
  else if (search.isError && shops.length === 0) empty = <RetryBlock error={search.error} onRetry={() => void search.refetch()} />;
  else if (shops.length === 0)
    empty = <EmptyState title={t('mobile.find.emptyTitle')} body={t('mobile.find.emptyBody')} action={{ title: t('mobile.find.clear'), onPress: () => { setFilters(emptyFilters); setText(''); } }} />;

  return (
    <FlatList
      style={{ backgroundColor: th.surface }}
      contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
      keyboardShouldPersistTaps="handled"
      data={shops}
      keyExtractor={(s) => s.id}
      ListHeaderComponent={header}
      ListEmptyComponent={empty ?? undefined}
      renderItem={({ item }) => <ShopCard shop={item} onOpen={() => push(router, `/s/${item.slug}`)} />}
      refreshControl={<RefreshControl refreshing={search.isRefetching && !search.isFetchingNextPage} onRefresh={() => void search.refetch()} />}
      onEndReachedThreshold={0.4}
      onEndReached={() => {
        if (search.hasNextPage && !search.isFetchingNextPage) void search.fetchNextPage();
      }}
      ListFooterComponent={
        search.isFetchingNextPage ? <Loading /> : search.hasNextPage && shops.length > 0 ? (
          <Button variant="secondary" title={t('mobile.find.loadMore')} onPress={() => void search.fetchNextPage()} testID="load-more" />
        ) : shops.length > 0 ? <Muted>{t('mobile.find.end')}</Muted> : undefined
      }
    />
  );
}
