import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { call } from '@/lib/call';
import { Banner, Chip, Loading, Muted, RetryBlock } from '@/ui';
import { canWrite, Screen, useFleet } from './common';
import { Devices } from './Devices';
import { ImportSheet } from './Import';
import { People } from './People';
import { Report } from './Report';
import { Requests } from './Requests';

const TABS = ['devices', 'import', 'requests', 'report', 'people'] as const;

export function OrganisationScreen({ id }: { id: string }) {
  const { t, lang, auth, th } = useFleet();
  const [tab, setTab] = useState<(typeof TABS)[number]>('devices');
  const q = useQuery({ queryKey: ['fleet', id, 'org', lang], queryFn: () => call(auth.client.GET('/v1/organizations/{organization_id}', { params: { path: { organization_id: id }, query: { lang } } })) });
  const org = q.data;
  return (
    <Screen>
      {q.isPending ? <Loading /> : null}
      {q.isError ? <RetryBlock error={q.error} hasCache={!!org} onRetry={() => void q.refetch()} /> : null}
      {org ? (
        <>
          <Text accessibilityRole="header" style={{ color: th.text, fontSize: 22, fontWeight: '700' }}>{org.name}</Text>
          <Muted>{[t(`fleet.kinds.${org.kind}`), org.district_name, t(org.verified ? 'fleet.verified' : 'fleet.unverified')].filter(Boolean).join(' · ')}</Muted>
          {org.status === 'closed' ? <Banner kind="info">{t('fleet.closed')}</Banner> : null}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }} accessibilityRole="radiogroup">
            {TABS.filter((k) => k !== 'import' || canWrite(org)).map((k) => <Chip key={k} label={t(`fleet.tabs.${k}`)} selected={tab === k} testID={`tab-${k}`} onPress={() => setTab(k)} />)}
          </View>
          {tab === 'devices' ? <Devices org={org} /> : null}
          {tab === 'import' ? <ImportSheet org={org} /> : null}
          {tab === 'requests' ? <Requests org={org} /> : null}
          {tab === 'report' ? <Report org={org} /> : null}
          {tab === 'people' ? <People org={org} /> : null}
        </>
      ) : null}
    </Screen>
  );
}
