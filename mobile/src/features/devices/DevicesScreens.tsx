import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Share, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { QrCode } from '@/features/quotes/QrCode';
import { PhotoStrip, type Photo } from '@/features/shop/PhotoStrip';
import { ValueTracker } from '@/features/tradein/Value';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push, replace } from '@/lib/nav';
import { Banner, Button, Card, Chip, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, SwitchRow, TextField, useTheme } from '@/ui';
import { leafCategories, useCategories } from '../find/queries';
import {
  ACQUIRED, BATTERY_STATES, DISPOSE_REASONS, SCOPES, SCREEN_STATES, dayLabel, deviceName, emptyRegisterForm, healthBody, identifierLines, registerBody, uploadReceipt,
  type Device, type RegisterForm, type Scope, type T,
} from './model';
import { ChainBadge, Timeline } from './Timeline';
import { GuidedCheck, ImpactCard, KnowMyDevice, Reminders } from '@/features/care/Care';

type Lang = 'rw' | 'en' | 'fr';

export function MyDevicesScreen() {
  const { t } = useI18n();
  const auth = useAuthManager();
  const router = useRouter();
  const list = useInfiniteQuery({
    queryKey: ['my-devices'],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/me/devices', { params: { query: { ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const tt = t as unknown as T;
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Heading>{t('passport.title')}</Heading>
      <Button title={t('passport.register')} onPress={() => push(router, '/devices/new')} testID="register-device" />
      <Button title={t('passport.receive')} variant="secondary" onPress={() => push(router, '/devices/accept')} testID="receive-device" />
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={t('passport.empty')} /> : null}
      {items.map((d) => (
        <Card key={d.id} label={deviceName(d)} onPress={() => push(router, `/devices/${d.id}`)} testID={`device-${d.id}`}>
          <Text style={{ fontWeight: '700' }}>{deviceName(d)}</Text>
          <Muted>{[d.category, ...identifierLines(d, tt)].join(' · ')}</Muted>
          <Muted>{`${t(`passport.status.${d.status}`)}${d.provisional ? ` · ${t('passport.provisional')}` : ''}`}</Muted>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('requests.loadMore')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
      <Reminders />
      <ImpactCard />
    </ScrollView>
  );
}

function HealthFields({ f, set }: { f: RegisterForm; set: (p: Partial<RegisterForm>) => void }) {
  const { t } = useI18n();
  return (
    <View style={{ gap: 10 }}>
      <SwitchRow label={t('passport.form.poweredOn')} value={f.powers_on === true} onValueChange={(v) => set({ powers_on: v })} />
      <Text accessibilityRole="header">{t('passport.form.screen')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {SCREEN_STATES.map((s) => <Chip key={s} label={t(`passport.form.screenState.${s}`)} selected={f.screen === s} onPress={() => set({ screen: f.screen === s ? '' : s })} />)}
      </View>
      <Text accessibilityRole="header">{t('passport.form.battery')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {BATTERY_STATES.map((s) => <Chip key={s} label={t(`passport.form.batteryState.${s}`)} selected={f.battery === s} onPress={() => set({ battery: f.battery === s ? '' : s })} />)}
      </View>
      <TextField label={t('passport.form.batteryPct')} value={f.battery_pct} onChangeText={(v) => set({ battery_pct: v })} keyboardType="number-pad" />
      <TextField label={t('passport.form.storageTotal')} value={f.storage_total} onChangeText={(v) => set({ storage_total: v })} keyboardType="number-pad" />
      <TextField label={t('passport.form.storageFree')} value={f.storage_free} onChangeText={(v) => set({ storage_free: v })} keyboardType="number-pad" />
    </View>
  );
}

export function RegisterDeviceScreen() {
  const { t } = useI18n();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const cats = useCategories();
  const [f, setF] = useState<RegisterForm>(emptyRegisterForm);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [key] = useState(() => `reg-${Date.now()}-${Math.random().toString(36).slice(2)}`);
  const set = (p: Partial<RegisterForm>) => setF((x) => ({ ...x, ...p }));
  const create = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/me/devices', { params: { header: { 'Idempotency-Key': key } }, body: registerBody({ ...f, receipt: photos[0]?.id ?? null }) })),
    onSuccess: (d) => { void qc.invalidateQueries({ queryKey: ['my-devices'] }); replace(router, `/devices/${d.id}`); },
  });
  const kinds = leafCategories(cats.data);
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('passport.form.title')}</Heading>
      <Text accessibilityRole="header">{t('passport.form.kind')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {kinds.map((c) => <Chip key={c.id} label={c.name} selected={f.category_id === c.id} onPress={() => set({ category_id: c.id })} />)}
      </View>
      <TextField label={t('passport.form.brand')} value={f.brand} onChangeText={(v) => set({ brand: v })} maxLength={40} />
      <TextField label={t('passport.form.modelName')} value={f.model_name} onChangeText={(v) => set({ model_name: v })} maxLength={60} />
      <TextField label={t('passport.form.nickname')} value={f.nickname} onChangeText={(v) => set({ nickname: v })} maxLength={40} />
      <TextField label={t('passport.form.imei')} hint={t('passport.form.imeiHint')} value={f.imei} onChangeText={(v) => set({ imei: v })} keyboardType="number-pad" maxLength={24} autoComplete="off" testID="device-imei" />
      <TextField label={t('passport.form.serial')} value={f.serial} onChangeText={(v) => set({ serial: v })} maxLength={40} autoCapitalize="characters" />
      <Text accessibilityRole="header">{t('passport.form.acquiredFrom')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {ACQUIRED.map((a) => <Chip key={a} label={t(`passport.form.acquired.${a}`)} selected={f.acquired_from === a} onPress={() => set({ acquired_from: f.acquired_from === a ? '' : a })} />)}
      </View>
      <TextField label={t('passport.form.price')} value={f.price} onChangeText={(v) => set({ price: v })} keyboardType="number-pad" />
      <Muted>{t('passport.form.receiptHint')}</Muted>
      <PhotoStrip photos={photos} onChange={setPhotos} purpose="evidence" max={1} label={t('passport.form.receipt')} upload={(uri, mime) => uploadReceipt(auth, uri, mime)} />
      <Heading>{t('passport.form.healthTitle')}</Heading>
      <Muted>{t('passport.form.healthHint')}</Muted>
      <HealthFields f={f} set={set} />
      {create.error ? <ErrorBanner error={create.error} /> : null}
      <Button title={t('passport.form.submit')} loading={create.isPending} disabled={!f.category_id} onPress={() => create.mutate()} testID="submit-device" />
    </ScrollView>
  );
}

export function AcceptTransferScreen() {
  const { t } = useI18n();
  const auth = useAuthManager();
  const router = useRouter();
  const [code, setCode] = useState('');
  const accept = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/me/devices/transfers/accept', { body: { code: code.trim() } })),
    onSuccess: (d) => replace(router, `/devices/${d.id}`),
  });
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('passport.accept.title')}</Heading>
      <TextField label={t('passport.accept.code')} hint={t('passport.accept.hint')} value={code} onChangeText={setCode} autoCapitalize="characters" autoCorrect={false} maxLength={24} testID="transfer-code-input" />
      {accept.error ? <ErrorBanner error={accept.error} /> : null}
      <Button title={t('passport.accept.submit')} loading={accept.isPending} disabled={code.trim().length < 8} onPress={() => accept.mutate()} testID="accept-transfer" />
    </ScrollView>
  );
}

export function DeviceScreen({ id }: { id: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const key = ['my-device', id, locale];
  const q = useQuery({ queryKey: key, queryFn: () => call(auth.client.GET('/v1/me/devices/{device_id}', { params: { path: { device_id: id }, query: { lang: locale as Lang } } })) });
  const path = { device_id: id };
  const [health, setHealth] = useState(emptyRegisterForm);
  const [note, setNote] = useState('');
  const [scope, setScope] = useState<Scope[]>(['identity', 'history']);
  const [includeValue, setIncludeValue] = useState(false);
  const [days, setDays] = useState('7');
  const [shop, setShop] = useState('');
  const [fresh, setFresh] = useState<string | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const [disposing, setDisposing] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const put = (d: Device) => qc.setQueryData(key, d);
  const shares = useQuery({ queryKey: ['my-device-shares', id], enabled: !!q.data, queryFn: () => call(auth.client.GET('/v1/me/devices/{device_id}/share-grants', { params: { path } })) });
  const saveHealth = useMutation({ mutationFn: () => call(auth.client.POST('/v1/me/devices/{device_id}/health', { params: { path }, body: healthBody(health) ?? {} })), onSuccess: (d) => { put(d); setHealth(emptyRegisterForm()); } });
  const toggle = useMutation({ mutationFn: (v: boolean) => call(auth.client.PATCH('/v1/me/devices/{device_id}', { params: { path }, body: { public_history: v } })), onSuccess: put });
  const addNote = useMutation({ mutationFn: () => call(auth.client.POST('/v1/me/devices/{device_id}/notes', { params: { path }, body: { body: note.trim() } })), onSuccess: () => { setNote(''); void refresh(); } });
  const delNote = useMutation({ mutationFn: (nid: string) => call(auth.client.DELETE('/v1/me/devices/{device_id}/notes/{note_id}', { params: { path: { ...path, note_id: nid } } })), onSuccess: () => void refresh() });
  const share = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/me/devices/{device_id}/share-grants', { params: { path }, body: { scope, include_value: includeValue, days: Number(days) || 7, ...(shop.trim() ? { business_slug: shop.trim() } : {}) } })),
    onSuccess: (g) => { setFresh(g.url ?? null); void qc.invalidateQueries({ queryKey: ['my-device-shares', id] }); },
  });
  const revoke = useMutation({ mutationFn: (gid: string) => call(auth.client.DELETE('/v1/me/devices/{device_id}/share-grants/{grant_id}', { params: { path: { ...path, grant_id: gid } } })), onSuccess: () => void qc.invalidateQueries({ queryKey: ['my-device-shares', id] }) });
  const transfer = useMutation({ mutationFn: () => call(auth.client.POST('/v1/me/devices/{device_id}/transfer', { params: { path } })), onSuccess: (c) => { setCode(c.code); void refresh(); } });
  const cancelTransfer = useMutation({ mutationFn: () => call(auth.client.DELETE('/v1/me/devices/{device_id}/transfer', { params: { path } })), onSuccess: () => { setCode(null); void refresh(); } });
  const dispose = useMutation({ mutationFn: (reason: (typeof DISPOSE_REASONS)[number]) => call(auth.client.POST('/v1/me/devices/{device_id}/dispose', { params: { path }, body: { reason } })), onSuccess: put });
  if (q.isPending) return <Loading />;
  if (q.isError || !q.data) return <RetryBlock error={q.error} onRetry={() => void q.refetch()} />;
  const d = q.data;
  const tt = t as unknown as T;
  const err = toggle.error ?? saveHealth.error ?? addNote.error ?? delNote.error ?? share.error ?? revoke.error ?? transfer.error ?? cancelTransfer.error ?? dispose.error;
  const sub = (title: string) => <Text accessibilityRole="header" style={{ color: th.text, fontSize: 18, fontWeight: '700', marginTop: 8 }}>{title}</Text>;
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <Heading>{deviceName(d)}</Heading>
      <Muted>{[d.category, ...identifierLines(d, tt)].join(' · ')}</Muted>
      <Muted>{`${t(`passport.status.${d.status}`)}${d.provisional ? ` · ${t('passport.provisional')}` : ''}`}</Muted>
      <ChainBadge chain={d.chain} />
      {d.status === 'active' ? <Button title={t('advisor.open')} variant="secondary" onPress={() => push(router, `/advisor?device=${id}`)} testID="open-advisor" /> : null}
      {d.status === 'active' ? <Button title={tt('tradeIn.start')} variant="secondary" onPress={() => push(router, `/trade-ins/new?device=${id}`)} testID="start-trade-in" /> : null}
      {d.status === 'active' ? <Button title={tt('cheki.book')} variant="secondary" onPress={() => push(router, `/cheki/new?device=${id}`)} testID="book-cheki" /> : null}
      <Button title={tt('tradeIn.title')} variant="ghost" onPress={() => push(router, '/trade-ins')} testID="open-trade-ins" />
      {d.status === 'active' ? <>{sub(tt('value.title'))}<ValueTracker deviceId={d.id} /></> : null}
      {sub(t('passport.detail.history'))}
      <Timeline events={d.events} />
      {sub(t('passport.detail.public'))}
      <Muted>{t('passport.detail.publicHelp')}</Muted>
      <QrCode value={d.public_url} label={t('passport.detail.qr')} />
      <Button title={t('passport.detail.copy')} variant="secondary" onPress={() => void Share.share({ message: `${deviceName(d)}\n${d.public_url}` })} testID="share-public" />
      <SwitchRow label={t('passport.detail.showHistory')} value={d.public_history} disabled={toggle.isPending} onValueChange={(v) => toggle.mutate(v)} />
      {err ? <ErrorBanner error={err} /> : null}
      {d.status === 'active' ? (
        <>
          <GuidedCheck deviceId={d.id} />
          <KnowMyDevice deviceId={d.id} />
          {sub(t('passport.health.title'))}
          <HealthFields f={health} set={(p) => setHealth((x) => ({ ...x, ...p }))} />
          <Button title={t('passport.health.submit')} variant="secondary" loading={saveHealth.isPending} disabled={healthBody(health) === null} onPress={() => saveHealth.mutate()} />

          {sub(t('passport.share.title'))}
          <Muted>{t('passport.share.help')}</Muted>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {SCOPES.map((s) => <Chip key={s} label={t(`passport.share.scopes.${s}`)} selected={scope.includes(s)} onPress={() => setScope((c) => (c.includes(s) ? c.filter((x) => x !== s) : [...c, s]))} />)}
            <Chip label={t('passport.share.scopes.value')} selected={includeValue} testID="include-value" onPress={() => setIncludeValue((v) => !v)} />
          </View>
          <TextField label={t('passport.share.days')} value={days} onChangeText={setDays} keyboardType="number-pad" />
          <TextField label={t('passport.share.shopSlug')} value={shop} onChangeText={setShop} autoCapitalize="none" />
          <Button title={shop.trim() ? t('passport.share.shop') : t('passport.share.link')} loading={share.isPending} disabled={scope.length === 0} onPress={() => share.mutate()} testID="create-share" />
          {fresh ? (
            <Banner kind="success">{`${t('passport.share.linkReady')} ${fresh}`}</Banner>
          ) : null}
          {fresh ? <Button title={t('passport.detail.copy')} variant="secondary" onPress={() => void Share.share({ message: fresh })} /> : null}
          {shares.data && shares.data.length === 0 ? <Muted>{t('passport.share.none')}</Muted> : null}
          {(shares.data ?? []).map((g) => (
            <Card key={g.id}>
              <Text style={{ fontWeight: '700' }}>{g.shop ? t('passport.share.toShop', { shop: g.shop.name }) : t('passport.share.anyone')}</Text>
              <Muted>{[...g.scope, ...(g.value_included ? (['value'] as const) : [])].map((s) => t(`passport.share.scopes.${s}`)).join(' · ')}</Muted>
              <Muted>{g.active ? t('passport.share.active', { date: dayLabel(g.expires_at) }) : t('passport.share.ended')}</Muted>
              {g.active ? <Button title={t('passport.share.revoke')} variant="ghost" onPress={() => revoke.mutate(g.id)} /> : null}
            </Card>
          ))}

          {sub(t('passport.transfer.title'))}
          <Muted>{t('passport.transfer.help')}</Muted>
          {code ? <Banner kind="success">{`${t('passport.transfer.code')} ${code}`}</Banner> : d.transfer_expires_at ? <Muted>{t('passport.detail.transferPending', { date: dayLabel(d.transfer_expires_at) })}</Muted> : null}
          {code || d.transfer_expires_at ? <Button title={t('passport.transfer.cancel')} variant="secondary" loading={cancelTransfer.isPending} onPress={() => cancelTransfer.mutate()} /> : <Button title={t('passport.transfer.start')} variant="secondary" loading={transfer.isPending} onPress={() => transfer.mutate()} testID="start-transfer" />}

          {sub(t('passport.notes.title'))}
          <Muted>{t('passport.notes.help')}</Muted>
          {d.notes.map((n) => (
            <Card key={n.id}>
              <Text>{n.body}</Text>
              <Button title={t('passport.notes.delete')} variant="ghost" onPress={() => delNote.mutate(n.id)} />
            </Card>
          ))}
          <TextField label={t('passport.notes.title')} value={note} onChangeText={setNote} multiline maxLength={500} />
          <Button title={t('passport.notes.add')} variant="secondary" loading={addNote.isPending} disabled={!note.trim()} onPress={() => addNote.mutate()} />

          {sub(t('passport.dispose.title'))}
          {disposing ? (
            <>
              <Muted>{t('passport.dispose.help')}</Muted>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {DISPOSE_REASONS.map((r) => <Chip key={r} label={t(`passport.dispose.reasons.${r}`)} onPress={() => dispose.mutate(r)} />)}
              </View>
            </>
          ) : <Button title={t('passport.detail.retire')} variant="ghost" onPress={() => setDisposing(true)} />}
        </>
      ) : null}
    </ScrollView>
  );
}
