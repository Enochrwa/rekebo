import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { useUnreadMessages } from '@/features/conversations/api';
import { OpenChatButton } from '@/features/conversations/OpenChatButton';
import { call } from '@/lib/call';
import { callShop, whatsappShop } from '@/lib/contact';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, Chip, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, useTheme, StatTile } from '@/ui';
import { Photos } from './CustomerScreens';
import { DECLINE_REASONS, isClosed } from './model';

type Lang = 'rw' | 'en' | 'fr';

export function ShopInboxScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const key = ['shop-requests', businessId, locale];
  const path = { business_id: businessId };
  const inbox = useInfiniteQuery({
    queryKey: key,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      call(
        auth.client.GET('/v1/businesses/{business_id}/requests', {
          params: { path, query: { lang: locale as Lang, ...(pageParam ? { cursor: pageParam } : {}) } },
        }),
      ),
    getNextPageParam: (l) => l.next_cursor ?? null,
    refetchInterval: 30_000,
  });
  const home = useQuery({
    queryKey: ['shop-dashboard', businessId],
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/dashboard', { params: { path } })),
    refetchInterval: 60_000,
  });
  const h = home.data;
  const shop = useQuery({ queryKey: ['biz', businessId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}', { params: { path } })) });
  const role = shop.data?.my_role;
  const unread = useUnreadMessages({ businessId });
  const accepting = inbox.data?.pages[0]?.accepting ?? true;
  const toggle = useMutation({
    mutationFn: () => call(auth.client.PUT('/v1/businesses/{business_id}/request-settings', { params: { path }, body: { accepting: !accepting } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });
  const items = inbox.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView
      style={{ backgroundColor: th.surface }}
      contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
      refreshControl={<RefreshControl refreshing={inbox.isRefetching} onRefresh={() => void inbox.refetch()} />}
    >
      {h ? (
        <View testID="shop-home" style={{ gap: 8 }}>
          <Heading>{t('shopHome.title')}</Heading>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
          <StatTile label={t('shopHome.newRequests')} value={h.new_requests} onPress={() => {}} />
          <StatTile label={t('shopHome.quotesWaiting')} value={h.quotes_waiting} onPress={() => push(router, `/biz/${businessId}/quotes`)} />
          <StatTile label={t('shopHome.activeRepairs')} value={h.active_repairs} onPress={() => push(router, `/biz/${businessId}/repairs`)} />
          <StatTile label={t('shopHome.ready')} value={h.ready_for_collection} onPress={() => push(router, `/biz/${businessId}/repairs`)} />
          <StatTile label={t('shopHome.awaiting')} value={h.awaiting_confirmation} onPress={() => push(router, `/biz/${businessId}/repairs`)} />
          <StatTile label={t('shopHome.overdue')} value={h.overdue} late onPress={() => push(router, `/biz/${businessId}/repairs`)} />
          </View>
        </View>
      ) : null}
      <Muted>{t('requests.alertsHint')}</Muted>
      <Button title={t('requests.alertsLink')} variant="ghost" onPress={() => push(router, '/notices')} />
      <Button title={unread > 0 ? `${t('chat.title')} (${unread})` : t('chat.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/messages`)} testID="open-messages" />
      <Button title={t('quotes.mine')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/quotes`)} testID="open-quotes" />
      <Button title={t('repairs.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/repairs`)} testID="open-repairs" />
      <Button title={t('disputes.shop.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/disputes`)} testID="open-disputes" />
      <Button title={t('summary.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/summary`)} testID="open-summary" />
      {role && role !== 'cashier' ? (
        <>
          <Button title={t('parts.findTitle')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/parts`)} testID="open-parts" />
          <Button title={t('partOrders.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/part-orders`)} testID="open-part-orders" />
          <Button title={t('market.sellTitle')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/sell`)} testID="open-sell" />
          <Button title={t('tradeIn.shop.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/trade-ins`)} testID="open-shop-trade-ins" />
          <Button title={t('fleet.shop.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/fleet`)} testID="open-shop-fleet" />
        </>
      ) : null}
      {role === 'owner' || role === 'manager' ? (
        <>
          <Button title={t('partOrders.asksTitle')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/part-asks`)} testID="open-part-asks" />
          <Button title={t('parts.supplierTitle')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/supplier`)} testID="open-supplier" />
        </>
      ) : null}
      <Button title={t('billing.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/billing`)} testID="open-billing" />
      <Button title={t('shop.endorse.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/team`)} testID="open-team" />
      <Button title={t('passport.shop.shared')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/devices`)} testID="open-shared-devices" />
      <Button title={h?.unanswered_reviews ? `${t('reviews.title')} (${t('reviews.unanswered', { count: h.unanswered_reviews })})` : t('reviews.title')} variant="secondary" onPress={() => push(router, `/biz/${businessId}/reviews`)} testID="open-reviews" />
      {inbox.data ? (
        <>
          <Muted>{accepting ? t('requests.accepting') : t('requests.paused')}</Muted>
          <Button title={accepting ? t('requests.pause') : t('requests.resume')} variant="secondary" loading={toggle.isPending} onPress={() => toggle.mutate()} testID="toggle-accepting" />
        </>
      ) : null}
      {toggle.isError ? <ErrorBanner error={toggle.error} /> : null}
      {inbox.isPending ? <Loading /> : null}
      {inbox.isError ? <RetryBlock error={inbox.error} hasCache={!!inbox.data} onRetry={() => void inbox.refetch()} /> : null}
      {inbox.isSuccess && items.length === 0 ? <EmptyState title={t('requests.inboxEmpty')} /> : null}
      {items.map((r) => (
        <Card key={r.id} label={`${r.category_name} · ${r.district_name}`} onPress={() => push(router, `/biz/${businessId}/requests/${r.id}`)} testID={`inbox-${r.id}`}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{`${r.category_name} · ${r.district_name}`}</Text>
          <Text numberOfLines={2} style={{ color: th.text }}>{r.description}</Text>
          <View style={{ alignSelf: 'flex-start', marginTop: 8, paddingHorizontal: 12, paddingVertical: 4, borderRadius: 999, backgroundColor: !isClosed(r.request_status) && r.my_status === 'notified' ? th.fill : th.muted }}>
            <Text style={{ fontWeight: '600', color: !isClosed(r.request_status) && r.my_status === 'notified' ? th.onPrimary : th.text }}>{isClosed(r.request_status) ? t(`requests.status.${r.request_status}`) : t(`requests.shopStatus.${r.my_status}`)}</Text>
          </View>
        </Card>
      ))}
      {inbox.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void inbox.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

export function ShopRequestScreen({ businessId, requestId }: { businessId: string; requestId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const [reason, setReason] = useState<(typeof DECLINE_REASONS)[number] | null>(null);
  const key = ['shop-request', businessId, requestId, locale];
  const params = { path: { business_id: businessId, request_id: requestId }, query: { lang: locale as Lang } };
  const request = useQuery({ queryKey: key, queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/requests/{request_id}', { params })) });
  const respond = useMutation({
    mutationFn: (action: 'interested' | 'declined') =>
      call(
        auth.client.POST('/v1/businesses/{business_id}/requests/{request_id}/respond', {
          params,
          body: { action, reason: action === 'declined' ? reason : null },
        }),
      ),
    onSuccess: async (data) => {
      qc.setQueryData(key, data);
      await qc.invalidateQueries({ queryKey: ['shop-requests', businessId] });
    },
  });
  const r = request.data;
  if (!r) return request.isError ? <RetryBlock error={request.error} onRetry={() => void request.refetch()} /> : <Loading />;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Heading>{`${r.category_name} · ${r.district_name}`}</Heading>
      <Muted>{`${t(`requests.urgencyOptions.${r.urgency}`)}${r.fault_code ? ` · ${t(`requests.faults.${r.fault_code}`)}` : ''}`}</Muted>
      <Text style={{ color: th.text }}>{r.description}</Text>
      <Photos photos={r.photos} />
      {r.my_status === 'declined' ? null : <OpenChatButton side={{ businessId }} requestId={requestId} title={t('chat.messageCustomer')} testID="message-customer" />}
      {isClosed(r.request_status) ? (
        <Banner>{t(`requests.status.${r.request_status}`)}</Banner>
      ) : (
        <>
          <Heading>{t(`requests.shopStatus.${r.my_status}`)}</Heading>
          {r.customer_phone ? (
            <Card>
              <Muted>{t('requests.customerPhone')}</Muted>
              <Text selectable style={{ color: th.text, fontSize: 18 }}>{r.customer_phone}</Text>
              <Button title={t('requests.call')} variant="secondary" onPress={() => void callShop(r.customer_phone)} />
              <Button title={t('requests.whatsapp')} variant="secondary" onPress={() => void whatsappShop(r.customer_phone)} />
            </Card>
          ) : (
            <Muted>{t('requests.phoneHidden')}</Muted>
          )}
          <Button title={t('quotes.sendQuote')} onPress={() => push(router, `/biz/${businessId}/quote?requestId=${requestId}`)} testID="send-quote-link" />
          {r.my_status !== 'interested' ? (
            <Button title={t('requests.interested')} loading={respond.isPending} onPress={() => respond.mutate('interested')} testID="interested" />
          ) : null}
          {r.my_status !== 'declined' ? (
            <>
              <Muted>{t('requests.declineReason')}</Muted>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {DECLINE_REASONS.map((x) => (
                  <Chip key={x} label={t(`requests.reasons.${x}`)} selected={reason === x} onPress={() => setReason(reason === x ? null : x)} />
                ))}
              </View>
              <Button title={t('requests.decline')} variant="secondary" disabled={respond.isPending} onPress={() => respond.mutate('declined')} testID="decline" />
            </>
          ) : null}
        </>
      )}
      {respond.isError ? <ErrorBanner error={respond.error} /> : null}
    </ScrollView>
  );
}
