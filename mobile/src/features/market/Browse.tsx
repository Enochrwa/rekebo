import { LISTING_GRADES, type ListingGrade } from '@rekebo/validators';
import { useInfiniteQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, Chip, EmptyState, Loading, Muted, RetryBlock, SwitchRow, TextField, useTheme } from '@/ui';

export function BrowseScreen() {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const [text, setText] = useState('');
  const [q, setQ] = useState('');
  const [grade, setGrade] = useState<ListingGrade | null>(null);
  const [inspected, setInspected] = useState(false);
  const list = useInfiniteQuery({
    queryKey: ['market', q, grade, inspected, locale],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      call(auth.client.GET('/v1/public/listings', {
        params: { query: { lang: locale as 'en', inspected_only: inspected, ...(q ? { q } : {}), ...(grade ? { grade: [grade] } : {}), ...(pageParam ? { before: pageParam } : {}) } },
      })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Muted>{tt('market.intro')}</Muted>
      <TextField label={tt('market.search')} value={text} onChangeText={setText} maxLength={60} returnKeyType="search" onSubmitEditing={() => setQ(text.trim())} testID="market-search" />
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }} accessibilityRole="radiogroup">
        <Chip label={tt('market.anyGrade')} selected={!grade} onPress={() => setGrade(null)} />
        {LISTING_GRADES.map((g) => <Chip key={g} label={tt('market.gradeN', { grade: g.toUpperCase() })} selected={grade === g} testID={`grade-${g}`} onPress={() => setGrade(g)} />)}
      </View>
      <SwitchRow label={tt('market.inspectedOnly')} value={inspected} onValueChange={setInspected} />
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={tt('market.empty')} /> : null}
      {items.map((l) => {
        const photo = l.photos[0]?.variants['w480']?.url ?? Object.values(l.photos[0]?.variants ?? {})[0]?.url;
        return (
          <Card key={l.id} label={l.title} testID={`listing-${l.id}`} onPress={() => push(router, `/market/${l.id}`)}>
            <View style={{ flexDirection: 'row', gap: 12 }}>
              {photo ? <Image source={{ uri: photo }} accessibilityIgnoresInvertColors style={{ width: 80, height: 80, borderRadius: 8 }} /> : null}
              <View style={{ flex: 1, gap: 4 }}>
                <Text style={{ color: th.text, fontWeight: '700' }}>{l.title}</Text>
                <Text style={{ color: th.text, fontWeight: '700' }}>{money(l.price, l.currency)}</Text>
                <Muted>{`${tt('market.sellerSays')} ${l.declared.grade.toUpperCase()}, ${l.inspected ? `${tt('market.inspection')} ${l.inspected.grade.toUpperCase()}` : tt('market.notInspected')}`}</Muted>
                <Muted>{[l.shop?.name, l.shop?.area_name].filter(Boolean).join(', ')}</Muted>
              </View>
            </View>
          </Card>
        );
      })}
      {list.hasNextPage ? <Button title={tt('market.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}
