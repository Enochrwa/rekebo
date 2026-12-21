import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, useTheme } from '@/ui';
import { callTagged, money, newKey } from './model';

export function ShopQuotesScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ['shop-quotes', businessId, locale],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/businesses/{business_id}/quotes', { params: { path: { business_id: businessId }, query: { lang: locale, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const act = useMutation({
    mutationFn: async ({ id, action }: { id: string; action: 'withdraw' | 'revise' }) => {
      const path = { business_id: businessId, quote_id: id };
      if (action === 'revise') {
        const q = await call(auth.client.POST('/v1/businesses/{business_id}/quotes/{quote_id}/revise', { params: { path, header: { 'Idempotency-Key': newKey() }, query: { lang: locale } } }));
        return { to: `/biz/${businessId}/quote?requestId=${q.request_id}` };
      }
      const { etag } = await callTagged(auth.client.GET('/v1/businesses/{business_id}/quotes/{quote_id}', { params: { path, query: { lang: locale } } }));
      await call(auth.client.POST('/v1/businesses/{business_id}/quotes/{quote_id}/withdraw', { params: { path, header: { 'Idempotency-Key': newKey(), 'If-Match': etag }, query: { lang: locale } } }));
      return { to: null };
    },
    onSuccess: async ({ to }) => {
      await qc.invalidateQueries({ queryKey: ['shop-quotes', businessId] });
      if (to) push(router, to);
    },
  });
  if (list.isLoading) return <Loading />;
  if (list.isError && !list.data) return <RetryBlock error={list.error} onRetry={() => void list.refetch()} />;
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} refreshControl={<RefreshControl refreshing={list.isRefetching} onRefresh={() => void list.refetch()} />}>
      <Heading>{t('quotes.mine')}</Heading>
      <Button title={t('quotes.walkIn.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/walk-in`)} testID="open-walk-in" />
      {items.length === 0 ? <EmptyState title={t('quotes.empty')} /> : null}
      {items.map((q) => (
        <Card key={q.id} testID={`shop-quote-${q.id}`}>
          <View style={{ gap: 6 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{`${q.item} · ${q.district_name}`}</Text>
            <Text style={{ color: th.text }}>{money(q.total_amount, q.currency)}</Text>
            <Muted>{t(`quotes.status.${q.status}`)}</Muted>
            {q.status === 'draft' ? <Button title={t('quotes.editQuote')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/quote?requestId=${q.request_id}`)} /> : null}
            {q.status === 'sent' ? <Button title={t('quotes.detail.withdraw')} variant="secondary" loading={act.isPending && act.variables?.id === q.id} onPress={() => act.mutate({ id: q.id, action: 'withdraw' })} /> : null}
            {['sent', 'declined', 'expired', 'not_chosen', 'withdrawn'].includes(q.status) ? <Button title={t('quotes.detail.revise')} variant="secondary" onPress={() => act.mutate({ id: q.id, action: 'revise' })} /> : null}
          </View>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
      {act.isError ? <ErrorBanner error={act.error} onReload={() => { act.reset(); void qc.invalidateQueries({ queryKey: ['shop-quotes', businessId] }); }} /> : null}
    </ScrollView>
  );
}
