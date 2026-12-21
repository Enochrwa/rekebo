import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { LinkDevice } from '@/features/devices/RepairDevice';
import { TicketSection } from '@/features/tickets/CustomerRepair';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { callShop, whatsappShop } from '@/lib/contact';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, TierBadge, useTheme } from '@/ui';
import { OpenChatButton } from '@/features/conversations/OpenChatButton';
import { CompareSection } from '@/features/quotes/CompareSection';
import { PushPromptCard } from '@/lib/push/PushPrompt';
import { isClosed } from './model';

type Lang = 'rw' | 'en' | 'fr';

export function Photos({ photos }: { photos: { id: string; variants: Record<string, Record<string, unknown>> }[] }) {
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {photos.map((p) => {
        const url = (p.variants['w480'] ?? Object.values(p.variants)[0])?.['url'];
        return typeof url === 'string' ? (
          <Image key={p.id} source={{ uri: url }} style={{ width: 96, height: 96, borderRadius: 8 }} accessibilityIgnoresInvertColors />
        ) : null;
      })}
    </View>
  );
}

export function MyRequestsScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const list = useInfiniteQuery({
    queryKey: ['my-requests', locale],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      call(auth.client.GET('/v1/me/requests', { params: { query: { lang: locale as Lang, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12 }}>
      {items.length > 0 ? <PushPromptCard /> : null}
      <Button title={t('repairs.mine')} variant="secondary" onPress={() => push(router, '/repairs')} testID="open-my-repairs" />
      <Button title={t('passport.title')} variant="secondary" onPress={() => push(router, '/devices')} testID="open-my-devices" />
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={t('requests.empty')} /> : null}
      {items.map((r) => (
        <Card key={r.id} label={r.category_name} onPress={() => push(router, `/requests/${r.id}`)} testID={`request-${r.id}`}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{r.category_name}</Text>
          <Text numberOfLines={2} style={{ color: th.text }}>{r.description}</Text>
          <Muted>{t(`requests.status.${r.status}`)}</Muted>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

export function RequestDetailScreen({ requestId }: { requestId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const key = ['my-request', requestId, locale];
  const params = { path: { request_id: requestId }, query: { lang: locale as Lang } };
  const request = useQuery({
    queryKey: key,
    queryFn: () => call(auth.client.GET('/v1/me/requests/{request_id}', { params })),
    refetchInterval: (q) => (q.state.data && !isClosed(q.state.data.status) ? (q.state.data.status === 'open' ? 3_000 : 30_000) : false),
  });
  const cancel = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/me/requests/{request_id}/cancel', { params })),
    onSuccess: (data) => qc.setQueryData(key, data),
  });
  const r = request.data;
  if (!r) return request.isError ? <RetryBlock error={request.error} onRetry={() => void request.refetch()} /> : <Loading />;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Heading>{`${r.category_name} · ${r.district_name}`}</Heading>
      <Banner kind={r.status === 'matched' || r.status === 'approved' ? 'success' : 'info'}>
        {r.status === 'matched' ? t('requests.sentTo', { count: r.recipient_count }) : t(`requests.status.${r.status}`)}
      </Banner>
      {r.status === 'unmatched' ? <Muted>{t('requests.unmatchedHelp')}</Muted> : null}
      <Text style={{ color: th.text }}>{r.description}</Text>
      <Photos photos={r.photos} />
      <TicketSection requestId={requestId} enabled={r.status === 'approved'} />
      {r.status === 'approved' ? <LinkDevice requestId={requestId} /> : null}
      <CompareSection requestId={requestId} enabled={r.status === 'matched' || r.status === 'approved'} />
      {r.shops.length ? <Heading>{t('requests.shops')}</Heading> : null}
      {r.shops.map((s) => (
        <Card key={s.business_id} testID={`shop-${s.business_id}`}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{s.name}</Text>
          <TierBadge tier={s.verification_tier} />
          <Muted>{t(`requests.shopStatus.${s.status}`)}</Muted>
          {s.status === 'declined' ? null : <OpenChatButton side={{}} requestId={requestId} businessId={s.business_id} title={t('chat.messageAction')} testID={`message-shop-${s.business_id}`} />}
          {s.contact_phone ? <Button title={t('requests.call')} variant="secondary" onPress={() => void callShop(s.contact_phone)} /> : null}
          {s.whatsapp_phone ? <Button title={t('requests.whatsapp')} variant="secondary" onPress={() => void whatsappShop(s.whatsapp_phone)} /> : null}
        </Card>
      ))}
      {cancel.isError ? <ErrorBanner error={cancel.error} /> : null}
      {isClosed(r.status) ? null : confirming ? (
        <>
          <Muted>{t('requests.cancelConfirm')}</Muted>
          <Button title={t('requests.cancel')} variant="danger" loading={cancel.isPending} onPress={() => cancel.mutate()} testID="confirm-cancel" />
          <Button title={t('requests.keep')} variant="secondary" onPress={() => setConfirming(false)} />
        </>
      ) : (
        <Button title={t('requests.cancel')} variant="ghost" onPress={() => setConfirming(true)} testID="cancel-request" />
      )}
    </ScrollView>
  );
}
