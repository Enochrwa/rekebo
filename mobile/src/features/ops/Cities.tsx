import { useQuery } from '@tanstack/react-query';
import { Text } from 'react-native';
import { Screen, useFleet } from '@/features/fleet/common';
import { call } from '@/lib/call';
import { Card, Loading, Muted, RetryBlock } from '@/ui';

/** Where each district stands. Plans are edited and CSVs downloaded on the web. */
export function CitiesScreen() {
  const { t, lang, auth, th } = useFleet();
  const cities = useQuery({ queryKey: ['admin', 'cities', lang], queryFn: () => call(auth.client.GET('/v1/admin/city-ops', { params: { query: { lang, days: 30 } } })) });
  return (
    <Screen>
      <Muted>{t('cities.days', { days: 30 })}</Muted>
      {cities.isPending ? <Loading /> : null}
      {cities.isError ? <RetryBlock error={cities.error} hasCache={!!cities.data} onRetry={() => void cities.refetch()} /> : null}
      {cities.data?.map((c) => (
        <Card key={c.district_id} testID={`city-${c.district_id}`}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{c.stage ? `${c.name} · ${t(`cities.stage_${c.stage}`)}` : c.name}</Text>
          {c.flags.map((f) => <Text key={f} style={{ color: th.text }}>{`⚠ ${t(`cities.flag_${f}`)}`}</Text>)}
          <Muted>{`${t('cities.working')}: ${c.working} · ${t('cities.active')}: ${c.active}${c.shop_target ? ` / ${c.shop_target}` : ''}`}</Muted>
          <Muted>{`${t('cities.requests')}: ${c.requests} · ${t('cities.quoted')}: ${c.quoted} · ${t('cities.median')}: ${c.median_minutes ?? '—'}`}</Muted>
          <Muted>{`${t('cities.completed')}: ${c.completed} · ${t('cities.disputes')}: ${c.disputes} · ${t('cities.inspectors')}: ${c.inspectors}`}</Muted>
        </Card>
      ))}
    </Screen>
  );
}
