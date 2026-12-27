import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Image, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, Chip, EmptyState, ErrorBanner, Loading, Muted, RetryBlock, useTheme } from '@/ui';
import { GradePair } from './common';

export const canModerateListings = (roles: readonly string[] | undefined) => !!roles?.some((r) => r === 'admin' || r === 'moderator');

export function AdminListingsScreen() {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [state, setState] = useState<'reported' | 'hidden'>('reported');
  const numbers = useQuery({ queryKey: ['admin', 'listings', 'numbers'], queryFn: () => call(auth.client.GET('/v1/admin/listings/numbers')) });
  const queue = useInfiniteQuery({
    queryKey: ['admin', 'listings', state],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/admin/listings', { params: { query: { state, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const decide = useMutation({
    mutationFn: (v: { id: string; decision: 'hide' | 'restore' }) => call(auth.client.POST('/v1/admin/listings/{listing_id}/{decision}', { params: { path: { listing_id: v.id, decision: v.decision } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'listings'] }),
  });
  const items = queue.data?.pages.flatMap((p) => p.items) ?? [];
  const n = numbers.data;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      {n ? <Muted>{tt('market.numbers', { verified: n.verified_sales, target: n.target, published: n.published, sold: n.sold, trades: n.trade_ins_completed })}</Muted> : null}
      <View style={{ flexDirection: 'row', gap: 8 }} accessibilityRole="radiogroup">
        {(['reported', 'hidden'] as const).map((s) => <Chip key={s} label={tt(`market.tab.${s}`)} selected={s === state} testID={`tab-${s}`} onPress={() => setState(s)} />)}
      </View>
      {queue.isPending ? <Loading /> : null}
      {queue.isError ? <RetryBlock error={queue.error} hasCache={!!queue.data} onRetry={() => void queue.refetch()} /> : null}
      {decide.error ? <ErrorBanner error={decide.error} /> : null}
      {queue.isSuccess && items.length === 0 ? <EmptyState title={tt('market.queueEmpty')} /> : null}
      {items.map((l) => (
        <Card key={l.id} testID={`queue-${l.id}`}>
          <View style={{ gap: 8 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{`${l.title}, ${money(l.price, l.currency)}`}</Text>
            <Muted>{l.shop?.name ?? ''}</Muted>
            <ScrollView horizontal contentContainerStyle={{ gap: 8 }}>
              {l.photos.map((p) => <Image key={p.id} accessibilityLabel={l.title} source={{ uri: p.variants['w480']?.url ?? Object.values(p.variants)[0]?.url ?? '' }} style={{ width: 96, height: 96, borderRadius: 8 }} />)}
            </ScrollView>
            <GradePair listing={l} />
            {l.description ? <Text style={{ color: th.text }}>{l.description}</Text> : null}
            {l.reports.length ? <Text style={{ color: th.danger }}>{l.reports.map((r) => tt(`market.reason.${r}`)).join(', ')}</Text> : null}
            <Button title={tt('market.hide')} testID="hide" onPress={() => decide.mutate({ id: l.id, decision: 'hide' })} />
            <Button title={tt('market.restore')} variant="secondary" testID="restore" onPress={() => decide.mutate({ id: l.id, decision: 'restore' })} />
          </View>
        </Card>
      ))}
      {queue.hasNextPage ? <Button title={tt('market.more')} variant="secondary" onPress={() => void queue.fetchNextPage()} /> : null}
    </ScrollView>
  );
}
