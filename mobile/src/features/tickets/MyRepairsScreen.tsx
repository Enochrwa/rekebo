import { useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, EmptyState, Heading, Loading, Muted, RetryBlock, useTheme } from '@/ui';
import { ProgressBar } from './ProgressBar';

export function MyRepairsScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const q = useQuery({
    queryKey: ['my-tickets', locale],
    queryFn: () => call(auth.client.GET('/v1/me/tickets', { params: { query: { lang: locale as 'rw' | 'en' | 'fr' } } })),
  });
  if (q.isLoading) return <Loading />;
  if (q.isError && !q.data) return <RetryBlock error={q.error} onRetry={() => void q.refetch()} />;
  const items = q.data?.items ?? [];
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => void q.refetch()} />}>
      <Heading>{t('repairs.mine')}</Heading>
      {items.length === 0 ? <EmptyState title={t('repairs.empty')} /> : null}
      {items.map((x) => (
        <Card key={x.id} testID={`my-repair-${x.id}`}>
          <View style={{ gap: 6 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{`${x.item} · ${x.shop.name}`}</Text>
            <Muted>{t(`repairs.status.${x.status}`)}</Muted>
            <ProgressBar status={x.status} />
            <Button title={t('repairs.open')} variant="secondary" onPress={() => push(router, `/requests/${x.request_id}`)} />
          </View>
        </Card>
      ))}
    </ScrollView>
  );
}
