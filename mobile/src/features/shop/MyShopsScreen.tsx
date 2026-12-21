import { useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, EmptyState, Loading, Muted, RetryBlock, TierBadge, useTheme } from '@/ui';
import { ClaimsCard } from '../claims/ClaimsCard';
import { canWork, useShopMode } from './shop-mode';

export function MyShopsScreen() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const shops = useQuery({ queryKey: ['my-shops'], queryFn: () => call(auth.client.GET('/v1/me/businesses')) });
  // One call for the counts of every shop; the list above still works when this is off or fails.
  const mode = useShopMode();
  const counts = new Map((mode.data?.shops ?? []).map((m) => [m.id, m.counts] as const));
  return (
    <ScrollView
      style={{ backgroundColor: th.surface }}
      contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 48 }}
      refreshControl={<RefreshControl refreshing={shops.isRefetching} onRefresh={() => { void shops.refetch(); void mode.refetch(); }} />}
    >
      <ClaimsCard />
      {shops.isPending ? <Loading /> : null}
      {shops.isError ? <RetryBlock error={shops.error} hasCache={!!shops.data} onRetry={() => void shops.refetch()} /> : null}
      {shops.data?.length === 0 ? <EmptyState title={t('mobile.shops.emptyTitle')} body={t('mobile.shops.emptyBody')} /> : null}
      {shops.data?.map((s) => (
        <View key={s.id} style={{ gap: 4 }}>
        <Card onPress={s.role === 'owner' || s.role === 'manager' ? () => push(router, `/biz/${s.id}`) : undefined} label={s.name} testID={`myshop-${s.id}`}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
            <Text style={{ flex: 1, color: th.text, fontSize: 17, fontWeight: '700' }}>{s.name}</Text>
            <TierBadge tier={s.verification_tier} />
          </View>
          <Muted>{t(`mobile.role.${s.role}`)}{s.status !== 'active' ? ` · ${s.status}` : ''}{s.role === 'owner' || s.role === 'manager' ? '' : ` · ${t('mobile.shops.managersOnly')}`}</Muted>
        </Card>
        {canWork(s) && counts.get(s.id) ? (
          <View style={{ gap: 8 }} testID={`shopmode-${s.id}`}>
            <Muted>{t('shopmode.summary', { n: counts.get(s.id)?.new_requests ?? 0, r: counts.get(s.id)?.active_repairs ?? 0, c: counts.get(s.id)?.ready_for_collection ?? 0 })}</Muted>
            {(counts.get(s.id)?.overdue ?? 0) > 0 ? <Muted>{t('shopmode.overdue', { n: counts.get(s.id)?.overdue ?? 0 })}</Muted> : null}
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              <Button title={`${t('requests.inbox')}${(counts.get(s.id)?.new_requests ?? 0) > 0 ? ` (${counts.get(s.id)?.new_requests})` : ''}`} onPress={() => push(router, `/biz/${s.id}/requests`)} testID={`inbox-open-${s.id}`} />
              <Button title={t('repairs.title')} variant="secondary" onPress={() => push(router, `/biz/${s.id}/repairs`)} testID={`repairs-open-${s.id}`} />
              <Button title={t('quotes.mine')} variant="secondary" onPress={() => push(router, `/biz/${s.id}/quotes`)} testID={`quotes-open-${s.id}`} />
              <Button title={`${t('chat.title')}${(counts.get(s.id)?.unread_messages ?? 0) > 0 ? ` (${counts.get(s.id)?.unread_messages})` : ''}`} variant="secondary" onPress={() => push(router, `/biz/${s.id}/messages`)} testID={`messages-open-${s.id}`} />
              <Button title={t('quotes.walkIn.title')} variant="secondary" onPress={() => push(router, `/biz/${s.id}/walk-in`)} testID={`walkin-open-${s.id}`} />
              <Button title={t('summary.title')} variant="ghost" onPress={() => push(router, `/biz/${s.id}/summary`)} testID={`summary-open-${s.id}`} />
            </View>
          </View>
        ) : (
          <Button title={t('requests.inbox')} variant="secondary" onPress={() => push(router, `/biz/${s.id}/requests`)} testID={`inbox-open-${s.id}`} />
        )}
        </View>
      ))}
    </ScrollView>
  );
}
