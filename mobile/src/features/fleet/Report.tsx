import type { components } from '@rekebo/api-client';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Share, Text, View } from 'react-native';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { Button, Card, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField } from '@/ui';
import { deviceName, useFleet, type Organisation } from './common';

type Group = components['schemas']['GroupOut'];
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export function Report({ org }: { org: Organisation }) {
  const { t, lang, auth, th } = useFleet();
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');
  const query = { lang, ...(DATE.test(since) ? { since } : {}), ...(DATE.test(until) ? { until } : {}) };
  const path = { organization_id: org.id };
  const report = useQuery({ queryKey: ['fleet', org.id, 'report', query.since ?? '', query.until ?? '', lang], queryFn: () => call(auth.client.GET('/v1/organizations/{organization_id}/report', { params: { path, query } })) });
  const share = useMutation({
    mutationFn: async (kind: 'devices' | 'departments') => {
      const file = await call(auth.client.GET('/v1/organizations/{organization_id}/export', { params: { path, query: { ...query, kind } } }));
      await Share.share({ title: file.filename, message: file.csv });
    },
  });
  const data = report.data;
  const row = (g: Group, none: string) => (
    <Card key={g.id ?? 'none'}>
      <Text style={{ color: th.text, fontWeight: '700' }}>{g.name ?? none}</Text>
      <Muted>{`${t('fleet.report.devices')}: ${g.devices} · ${t('fleet.report.disposed')}: ${g.disposed} · ${t('fleet.report.inRequest')}: ${g.in_request}`}</Muted>
      <Muted>{`${t('fleet.report.repairs')}: ${g.repairs} · ${t('fleet.report.spend')}: ${money(g.spend, 'RWF')}`}</Muted>
    </Card>
  );
  return (
    <View style={{ gap: 12 }}>
      <TextField label={t('fleet.report.from')} value={since} onChangeText={setSince} placeholder={data?.since} maxLength={10} />
      <TextField label={t('fleet.report.to')} value={until} onChangeText={setUntil} placeholder={data?.until} maxLength={10} />
      {report.isPending ? <Loading /> : null}
      {report.isError ? <RetryBlock error={report.error} hasCache={!!data} onRetry={() => void report.refetch()} /> : null}
      {share.error ? <ErrorBanner error={share.error} /> : null}
      {data ? (
        <>
          <Card testID="report-total">
            <Muted>{`${t('fleet.report.devices')}: ${data.total.devices} · ${t('fleet.report.repairs')}: ${data.total.repairs}`}</Muted>
            <Text style={{ color: th.text, fontSize: 20, fontWeight: '700' }}>{money(data.total.spend, data.currency)}</Text>
            <Muted>{t('fleet.report.spendHint')}</Muted>
          </Card>
          <Heading>{t('fleet.report.byDepartment')}</Heading>
          {data.departments.map((g) => row(g, t('fleet.devices.noDepartment')))}
          <Heading>{t('fleet.report.byCategory')}</Heading>
          {data.categories.map((g) => row(g, '—'))}
          {data.watch.length ? (
            <Card>
              <Text style={{ color: th.text, fontWeight: '700' }}>{t('fleet.report.watch')}</Text>
              <Muted>{t('fleet.report.watchHint')}</Muted>
              {data.watch.map((d) => <Muted key={d.id}>{`${d.asset_tag ? `${d.asset_tag} · ` : ''}${deviceName(d)} · ${t('fleet.devices.repairs', { count: d.repairs })}`}</Muted>)}
            </Card>
          ) : null}
        </>
      ) : null}
      <Button title={t('fleet.report.exportDevices')} variant="secondary" testID="export-devices" onPress={() => share.mutate('devices')} />
      <Button title={t('fleet.report.exportDepartments')} variant="secondary" onPress={() => share.mutate('departments')} />
    </View>
  );
}
