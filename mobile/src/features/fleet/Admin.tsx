import type { components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Text } from 'react-native';
import { call } from '@/lib/call';
import { Button, Card, ErrorBanner, Loading, Muted, RetryBlock, SwitchRow, TextField } from '@/ui';
import { digits, Screen, useFleet } from './common';

type Row = components['schemas']['StaffOrganisationOut'];

export function AdminFleetScreen() {
  const { t, lang, auth } = useFleet();
  const qc = useQueryClient();
  const [unverified, setUnverified] = useState(true);
  const numbers = useQuery({ queryKey: ['admin', 'fleet', 'numbers'], retry: false, queryFn: () => call(auth.client.GET('/v1/admin/fleet/numbers')) });
  const list = useInfiniteQuery({
    queryKey: ['admin', 'fleet', unverified, lang],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/admin/organizations', { params: { query: { unverified, lang, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const changed = () => void qc.invalidateQueries({ queryKey: ['admin', 'fleet'] });
  const n = numbers.data;
  return (
    <Screen>
      {n ? (
        <Card testID="fleet-numbers">
          {([['organisations', n.organisations], ['verified', n.verified], ['withDevices', n.with_devices], ['devices', n.devices], ['withWork', n.with_completed_work]] as const).map(([k, v]) => <Muted key={k}>{`${t(`fleet.admin.${k}`)}: ${v}`}</Muted>)}
        </Card>
      ) : null}
      <SwitchRow label={t('fleet.admin.unverifiedOnly')} value={unverified} onValueChange={setUnverified} />
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.data?.pages.flatMap((p) => p.items).map((o) => <AdminRow key={o.id} org={o} onChanged={changed} />)}
      {list.hasNextPage ? <Button title={t('fleet.devices.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </Screen>
  );
}

export function AdminRow({ org: o, onChanged }: { org: Row; onChanged: () => void }) {
  const { t, auth, th } = useFleet();
  const [limit, setLimit] = useState(String(o.device_limit));
  const path = { organization_id: o.id };
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: onChanged });
  return (
    <Card>
      <Text style={{ color: th.text, fontWeight: '700' }}>{o.name}</Text>
      <Muted>{[t(`fleet.kinds.${o.kind}`), o.district_name, o.contact_phone, t('fleet.devices.count', { count: o.devices })].filter(Boolean).join(' · ')}</Muted>
      {act.error ? <ErrorBanner error={act.error} /> : null}
      <Button title={t(o.verified ? 'fleet.admin.unverify' : 'fleet.admin.verify')} testID={`verify-${o.id}`} variant={o.verified ? 'secondary' : 'primary'} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/organizations/{organization_id}/verification', { params: { path }, body: { verified: !o.verified } })))} />
      <TextField label={t('fleet.admin.limit')} value={limit} onChangeText={(v) => setLimit(digits(v))} keyboardType="number-pad" />
      <Button title={t('fleet.save')} variant="ghost" disabled={!Number(limit)} onPress={() => act.mutate(() => call(auth.client.PUT('/v1/admin/organizations/{organization_id}/device-limit', { params: { path }, body: { limit: Number(limit) } })))} />
    </Card>
  );
}
