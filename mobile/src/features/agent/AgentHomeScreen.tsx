import { useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { RefreshControl, ScrollView, Text } from 'react-native';
import { ApiError } from '@rekebo/api-client';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, EmptyState, Loading, Muted, RetryBlock, TierBadge, useTheme } from '@/ui';

/** True when the signed-in user carries the platform `agent` role (MeOut.roles). */
export const isAgentUser = (roles: readonly string[] | undefined): boolean => !!roles?.includes('agent');

export function AgentHomeScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const list = useQuery({
    queryKey: ['agent-shops'],
    retry: false,
    queryFn: () => call(auth.client.GET('/v1/agent/my-businesses')),
  });
  if (list.isPending) return <Loading />;
  if (list.error instanceof ApiError && list.error.status === 403) return <EmptyState title={t('mobile.agent.notAgent')} />;
  if (list.isError) return <RetryBlock error={list.error} onRetry={() => void list.refetch()} />;
  return (
    <ScrollView
      style={{ backgroundColor: th.surface }}
      contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
      refreshControl={<RefreshControl refreshing={list.isRefetching} onRefresh={() => void list.refetch()} />}
    >
      <Button title={t('mobile.agent.onboard')} onPress={() => push(router, '/agent/onboard')} testID="agent-onboard" />
      <Button variant="secondary" title={t('payouts.mine')} onPress={() => push(router, '/agent/earnings')} testID="agent-earnings" />
      {list.data.length === 0 ? <Banner>{t('mobile.agent.empty')}</Banner> : null}
      {list.data.map((b) => (
        <Card key={b.business_id} onPress={() => push(router, `/agent/${b.business_id}`)} label={b.name} testID={`agent-shop-${b.business_id}`}>
          <Text style={{ color: th.text, fontWeight: '700', fontSize: 16 }}>{b.name}</Text>
          <TierBadge tier={b.tier} />
          <Muted>{t('mobile.agent.owner')}: {b.owner_phone_masked}</Muted>
          <Muted>
            {t(`mobile.agent.claim.${b.claim_status}`)}
            {b.claim_status === 'pending' ? ` · ${t('mobile.agent.claimExpires', { date: new Date(b.claim_expires_at).toLocaleDateString(locale) })}` : ''}
          </Muted>
        </Card>
      ))}
    </ScrollView>
  );
}
