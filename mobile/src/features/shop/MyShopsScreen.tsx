import { useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, EmptyState, Loading, Muted, RetryBlock, TierBadge, useTheme } from '@/ui';
import { ClaimsCard } from '../claims/ClaimsCard';

export function MyShopsScreen() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const shops = useQuery({ queryKey: ['my-shops'], queryFn: () => call(auth.client.GET('/v1/me/businesses')) });
  return (
    <ScrollView
      style={{ backgroundColor: th.surface }}
      contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 48 }}
      refreshControl={<RefreshControl refreshing={shops.isRefetching} onRefresh={() => void shops.refetch()} />}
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
        <Button title={t('requests.inbox')} variant="secondary" onPress={() => push(router, `/biz/${s.id}/requests`)} testID={`inbox-open-${s.id}`} />
        </View>
      ))}
    </ScrollView>
  );
}
