import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { Banner, Button, Card, ErrorBanner, Loading, Muted, RetryBlock, TextField } from '@/ui';
import { canWrite, Choice, deviceName, digits, useDepartments, useDeviceKinds, useFleet, useIntentKey, type Department, type FleetDevice, type Organisation } from './common';

const REASONS = ['recycled', 'discarded', 'lost', 'other'] as const;

export function Devices({ org }: { org: Organisation }) {
  const { t, lang, auth } = useFleet();
  const qc = useQueryClient();
  const [q, setQ] = useState('');
  const [department, setDepartment] = useState('all');
  const [adding, setAdding] = useState(false);
  const [code, setCode] = useState('');
  const departments = useDepartments(org.id);
  const list = useInfiniteQuery({
    queryKey: ['fleet', org.id, 'devices', q, department, lang],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/organizations/{organization_id}/devices', { params: { path: { organization_id: org.id }, query: { lang, ...(q.trim() ? { q: q.trim() } : {}), ...(department !== 'all' ? { department_id: department } : {}), ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const changed = () => void qc.invalidateQueries({ queryKey: ['fleet', org.id] });
  const receive = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/organizations/{organization_id}/devices/receive', { params: { path: { organization_id: org.id } }, body: { code: code.trim() } })),
    onSuccess: () => { setCode(''); changed(); },
  });
  const write = canWrite(org);
  return (
    <View style={{ gap: 12 }}>
      <TextField label={t('fleet.devices.search')} value={q} onChangeText={setQ} maxLength={60} />
      {departments.data?.length ? <Choice label={t('fleet.devices.department')} value={department} onChange={setDepartment} options={[{ value: 'all', label: t('fleet.devices.allDepartments') }, ...departments.data.map((d) => ({ value: d.id, label: d.name }))]} /> : null}
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.data ? <Muted>{t('fleet.devices.count', { count: list.data.pages[0]?.total ?? 0 })}</Muted> : null}
      {list.isSuccess && items.length === 0 && !q && department === 'all' ? <Muted>{t('fleet.devices.none')}</Muted> : null}
      {items.map((d) => <DeviceCard key={d.id} org={org} device={d} departments={departments.data ?? []} write={write} onChanged={changed} />)}
      {list.hasNextPage ? <Button title={t('fleet.devices.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
      {write ? (
        <>
          <Button title={t('fleet.devices.add')} variant="secondary" testID="add-device" onPress={() => setAdding((v) => !v)} />
          {adding ? <AddDevice org={org} departments={departments.data ?? []} onChanged={changed} /> : null}
          <TextField label={t('fleet.devices.receiveCode')} value={code} onChangeText={setCode} autoCapitalize="characters" autoCorrect={false} testID="receive-code" />
          {receive.error ? <ErrorBanner error={receive.error} /> : null}
          <Button title={t('fleet.devices.receive')} variant="secondary" testID="receive" loading={receive.isPending} disabled={code.trim().length < 6} onPress={() => receive.mutate()} />
        </>
      ) : null}
    </View>
  );
}

export function DeviceCard({ org, device: d, departments, write, onChanged }: { org: Organisation; device: FleetDevice; departments: Department[]; write: boolean; onChanged: () => void }) {
  const { t, auth, th } = useFleet();
  const [open, setOpen] = useState(false);
  const [tag, setTag] = useState(d.asset_tag ?? '');
  const [custodian, setCustodian] = useState(d.custodian ?? '');
  const [department, setDepartment] = useState(d.department_id ?? 'none');
  const [reason, setReason] = useState<(typeof REASONS)[number]>('recycled');
  const [code, setCode] = useState('');
  const path = { organization_id: org.id, device_id: d.id };
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: onChanged });
  const facts = [
    d.status === 'disposed' ? t('fleet.devices.disposed') : d.in_request ? t('fleet.devices.inRequest') : null,
    d.repairs ? t('fleet.devices.repairs', { count: d.repairs }) : null,
    d.price_amount !== null ? money(d.price_amount, 'RWF') : null,
  ].filter(Boolean).join(' · ');
  return (
    <Card testID={`device-${d.id}`}>
      <Text style={{ color: th.text, fontWeight: '700' }}>{`${d.asset_tag ? `${d.asset_tag} · ` : ''}${deviceName(d)}`}</Text>
      <Muted>{[d.category_name, departments.find((x) => x.id === d.department_id)?.name, d.custodian].filter(Boolean).join(' · ')}</Muted>
      {facts ? <Muted>{facts}</Muted> : null}
      {write ? <Button title={t('fleet.devices.manage')} variant="ghost" testID={`manage-${d.id}`} onPress={() => setOpen((v) => !v)} /> : null}
      {open ? (
        <>
          <TextField label={t('fleet.devices.assetTag')} value={tag} onChangeText={setTag} maxLength={40} />
          <TextField label={t('fleet.devices.custodian')} value={custodian} onChangeText={setCustodian} maxLength={60} />
          <Choice label={t('fleet.devices.department')} value={department} onChange={setDepartment} options={[{ value: 'none', label: t('fleet.devices.noDepartment') }, ...departments.map((x) => ({ value: x.id, label: x.name }))]} />
          {act.error ? <ErrorBanner error={act.error} /> : null}
          <Button title={t('fleet.save')} variant="secondary" loading={act.isPending} onPress={() => act.mutate(() => call(auth.client.PATCH('/v1/organizations/{organization_id}/devices/{device_id}', { params: { path }, body: { asset_tag: tag.trim() || null, custodian: custodian.trim() || null, department_id: department === 'none' ? null : department } })))} />
          {d.status === 'active' && !d.in_request ? (
            <>
              <Button title={t('fleet.devices.release')} variant="ghost" testID={`release-${d.id}`} onPress={() => act.mutate(async () => { setCode((await call(auth.client.POST('/v1/organizations/{organization_id}/devices/{device_id}/transfer', { params: { path } }))).code); })} />
              {code ? <Banner kind="info">{`${t('fleet.devices.releaseHint')} ${code}`}</Banner> : null}
              <Choice label={t('fleet.devices.reason')} value={reason} onChange={setReason} options={REASONS.map((r) => ({ value: r, label: t(`fleet.devices.reasons.${r}`) }))} />
              <Button title={t('fleet.devices.dispose')} variant="danger" onPress={() => act.mutate(() => call(auth.client.POST('/v1/organizations/{organization_id}/devices/{device_id}/dispose', { params: { path }, body: { reason } })))} />
            </>
          ) : null}
        </>
      ) : null}
    </Card>
  );
}

function AddDevice({ org, departments, onChanged }: { org: Organisation; departments: Department[]; onChanged: () => void }) {
  const { t, auth } = useFleet();
  const kinds = useDeviceKinds();
  const keyFor = useIntentKey();
  const empty = { category_id: '', brand: '', model_name: '', serial: '', imei: '', asset_tag: '', department_id: 'none', custodian: '', acquired_on: '', price: '' };
  const [v, setV] = useState(empty);
  const set = (name: keyof typeof empty) => (value: string) => setV((now) => ({ ...now, [name]: value }));
  const add = useMutation({
    mutationFn: () => {
      const { price, category_id, department_id, ...rest } = v;
      const body = {
        ...Object.fromEntries(Object.entries(rest).filter(([, x]) => x !== '')),
        category_id,
        ...(department_id !== 'none' ? { department_id } : {}),
        ...(price ? { price_amount: Number(price) } : {}),
      };
      return call(auth.client.POST('/v1/organizations/{organization_id}/devices', { params: { path: { organization_id: org.id }, header: { 'Idempotency-Key': keyFor(body) } }, body }));
    },
    onSuccess: () => { keyFor.done(); setV(empty); onChanged(); },
  });
  return (
    <View style={{ gap: 12 }}>
      <Choice label={t('fleet.devices.category')} testID="kind" value={v.category_id} onChange={set('category_id')} options={kinds.map((c) => ({ value: c.id, label: c.name }))} />
      <TextField label={t('fleet.devices.brand')} value={v.brand} onChangeText={set('brand')} maxLength={40} />
      <TextField label={t('fleet.devices.model')} value={v.model_name} onChangeText={set('model_name')} maxLength={60} />
      <TextField label={t('fleet.devices.serial')} value={v.serial} onChangeText={set('serial')} maxLength={40} autoCapitalize="characters" autoCorrect={false} />
      <TextField label={t('fleet.devices.imei')} value={v.imei} onChangeText={set('imei')} maxLength={24} keyboardType="number-pad" />
      <TextField label={t('fleet.devices.assetTag')} value={v.asset_tag} onChangeText={set('asset_tag')} maxLength={40} />
      <Choice label={t('fleet.devices.department')} value={v.department_id} onChange={set('department_id')} options={[{ value: 'none', label: t('fleet.devices.noDepartment') }, ...departments.map((x) => ({ value: x.id, label: x.name }))]} />
      <TextField label={t('fleet.devices.custodian')} value={v.custodian} onChangeText={set('custodian')} maxLength={60} />
      <TextField label={t('fleet.devices.acquiredOn')} value={v.acquired_on} onChangeText={set('acquired_on')} placeholder="2026-01-31" maxLength={10} />
      <TextField label={t('fleet.devices.price')} value={v.price} onChangeText={(x) => set('price')(digits(x))} keyboardType="number-pad" maxLength={10} />
      {add.error ? <ErrorBanner error={add.error} /> : null}
      <Button title={t('fleet.devices.add')} testID="save-device" loading={add.isPending} disabled={!v.category_id} onPress={() => add.mutate()} />
    </View>
  );
}
