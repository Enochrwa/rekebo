import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, Chip, ErrorBanner, Heading, Loading, Muted, useTheme } from '@/ui';
import { CORRECTION_REASONS, COMPONENTS, GRADES, OUTCOMES, SHOP_EVENT_TYPES, deviceName, identifierLines, type T } from './model';
import { ChainBadge, Timeline } from './Timeline';

type Lang = 'rw' | 'en' | 'fr';

/** Customer: say which of my devices a repair was, so it lands on that device's verified history. */
export function LinkDevice({ requestId }: { requestId: string }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const router = useRouter();
  const qc = useQueryClient();
  const key = ['request-device', requestId];
  const linked = useQuery({ queryKey: key, retry: false, queryFn: () => call(auth.client.GET('/v1/me/requests/{request_id}/device', { params: { path: { request_id: requestId } } })) });
  const mine = useQuery({ queryKey: ['my-devices-pick'], queryFn: () => call(auth.client.GET('/v1/me/devices', { params: { query: {} } })) });
  const save = useMutation({
    mutationFn: (deviceId: string) => call(auth.client.PUT('/v1/me/requests/{request_id}/device', { params: { path: { request_id: requestId } }, body: { device_id: deviceId } })),
    onSuccess: (d) => { qc.setQueryData(key, d); void qc.invalidateQueries({ queryKey: ['my-devices'] }); },
  });
  if (!linked.data) return null;
  const current = linked.data.device;
  const choices = (mine.data?.items ?? []).filter((d) => d.status === 'active' && d.id !== current?.id);
  return (
    <Card testID="link-device">
      <View style={{ gap: 8 }}>
        <Heading>{t('passport.link.title')}</Heading>
        <Muted>{t('passport.link.help')}</Muted>
        {current ? (
          <>
            <Text>{`${t('passport.link.linked', { name: deviceName(current) })}${linked.data.recorded ? ` · ${t('passport.link.recorded')}` : ''}`}</Text>
            <Button title={t('passport.link.open')} variant="secondary" onPress={() => push(router, `/devices/${current.id}`)} />
          </>
        ) : <Muted>{t('passport.link.none')}</Muted>}
        {choices.length ? <Muted>{t('passport.link.choose')}</Muted> : null}
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {choices.map((d) => <Chip key={d.id} label={deviceName(d)} onPress={() => save.mutate(d.id)} testID={`link-${d.id}`} />)}
        </View>
        {save.error ? <ErrorBanner error={save.error} /> : null}
      </View>
    </Card>
  );
}

/** Shop: the Passport of a device, with the form to add to it (only when the shop has a job or a grant). */
export function ShopDeviceView({ businessId, deviceId }: { businessId: string; deviceId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const key = ['shop-device', businessId, deviceId, locale];
  const q = useQuery({ queryKey: key, queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/devices/{device_id}', { params: { path: { business_id: businessId, device_id: deviceId }, query: { lang: locale as Lang } } })) });
  const [type, setType] = useState<(typeof SHOP_EVENT_TYPES)[number]>('inspected');
  const [component, setComponent] = useState<(typeof COMPONENTS)[number]>('screen');
  const [grade, setGrade] = useState<(typeof GRADES)[number] | null>(null);
  const [outcome, setOutcome] = useState<(typeof OUTCOMES)[number] | null>(null);
  const [idem, setIdem] = useState(() => `ev-${Date.now()}-${Math.random().toString(36).slice(2)}`);
  const base = { business_id: businessId, device_id: deviceId };
  const add = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/devices/{device_id}/events', {
      params: { path: base, header: { 'Idempotency-Key': idem } },
      body: { type, component, part_grade: type === 'part_replaced' ? grade : null, outcome: type === 'inspected' ? outcome : null },
    })),
    onSuccess: (d) => { qc.setQueryData(key, d); setIdem(`ev-${Date.now()}-${Math.random().toString(36).slice(2)}`); },
  });
  const correct = useMutation({
    mutationFn: (v: { id: string; reason: (typeof CORRECTION_REASONS)[number] }) => call(auth.client.POST('/v1/businesses/{business_id}/devices/{device_id}/events/{event_id}/correction', { params: { path: { ...base, event_id: v.id } }, body: { reason: v.reason } })),
    onSuccess: (d) => qc.setQueryData(key, d),
  });
  if (q.isPending) return <Loading />;
  if (!q.data) return <ErrorBanner error={q.error} />;
  const d = q.data;
  const tt = t as unknown as T;
  const mine = d.events.filter((e) => e.own && !e.corrected && (SHOP_EVENT_TYPES as readonly string[]).includes(e.type));
  const needsGrade = type === 'part_replaced' && !grade;
  const needsOutcome = type === 'inspected' && !outcome;
  return (
    <View style={{ gap: 10 }} testID="shop-device">
      <Text style={{ color: th.text, fontWeight: '700', fontSize: 17 }}>{deviceName({ nickname: null, brand: d.brand, model_name: d.model_name, category: d.category })}</Text>
      <Muted>{[d.category, ...identifierLines(d, tt)].join(' · ')}</Muted>
      <ChainBadge chain={d.chain} />
      <Timeline events={d.events} />
      {mine.map((e) => (
        <View key={e.id} style={{ gap: 6 }}>
          <Muted>{`${t('passport.shop.correct')} · ${t(`passport.event.${e.type}`)}`}</Muted>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {CORRECTION_REASONS.map((r) => <Chip key={r} label={t(`passport.reason.${r}`)} onPress={() => correct.mutate({ id: e.id, reason: r })} />)}
          </View>
        </View>
      ))}
      {d.can_record ? (
        <Card>
          <View style={{ gap: 8 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{t('passport.shop.add')}</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {SHOP_EVENT_TYPES.map((x) => <Chip key={x} label={t(`passport.shop.types.${x}`)} selected={type === x} onPress={() => setType(x)} testID={`type-${x}`} />)}
            </View>
            <Muted>{t('passport.shop.component')}</Muted>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {COMPONENTS.map((x) => <Chip key={x} label={t(`passport.component.${x}`)} selected={component === x} onPress={() => setComponent(x)} />)}
            </View>
            {type === 'part_replaced' ? (
              <>
                <Muted>{t('passport.shop.grade')}</Muted>
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                  {GRADES.map((x) => <Chip key={x} label={t(`passport.grade.${x}`)} selected={grade === x} onPress={() => setGrade(x)} />)}
                </View>
              </>
            ) : null}
            {type === 'inspected' ? (
              <>
                <Muted>{t('passport.shop.outcome')}</Muted>
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                  {OUTCOMES.map((x) => <Chip key={x} label={t(`passport.outcome.${x}`)} selected={outcome === x} onPress={() => setOutcome(x)} />)}
                </View>
              </>
            ) : null}
            <Button title={t('passport.shop.submit')} loading={add.isPending} disabled={needsGrade || needsOutcome} onPress={() => add.mutate()} testID="add-device-event" />
          </View>
        </Card>
      ) : <Muted>{t('passport.shop.cantRecord')}</Muted>}
      {add.error || correct.error ? <ErrorBanner error={add.error ?? correct.error} /> : null}
    </View>
  );
}

/** On a shop repair: the linked device's Passport, if there is one. */
export function ShopTicketDevice({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const q = useQuery({ queryKey: ['shop-ticket-device', ticketId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/tickets/{ticket_id}/device', { params: { path: { business_id: businessId, ticket_id: ticketId } } })) });
  if (!q.data || !('device_id' in q.data)) return null;
  return (
    <View style={{ gap: 8 }}>
      <Heading>{t('passport.shop.title')}</Heading>
      {q.data.device_id ? <ShopDeviceView businessId={businessId} deviceId={q.data.device_id} /> : <Muted>{t('passport.shop.none')}</Muted>}
    </View>
  );
}

export function ShopSharedDevicesScreen({ businessId }: { businessId: string }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const router = useRouter();
  const q = useQuery({ queryKey: ['shop-shared-devices', businessId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/shared-devices', { params: { path: { business_id: businessId } } })) });
  const tt = t as unknown as T;
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12 }}>
      <Heading>{t('passport.shop.shared')}</Heading>
      {q.isPending ? <Loading /> : null}
      {q.data && q.data.length === 0 ? <Muted>{t('passport.shop.sharedEmpty')}</Muted> : null}
      {(q.data ?? []).map((s) => (
        <Card key={s.device.id} onPress={() => push(router, `/biz/${businessId}/device?deviceId=${s.device.id}`)} label={deviceName(s.device)}>
          <Text style={{ fontWeight: '700' }}>{deviceName(s.device)}</Text>
          <Muted>{`${[s.device.category, ...identifierLines(s.device, tt)].join(' · ')} · ${t('passport.shop.until', { date: s.expires_at.slice(0, 10) })}`}</Muted>
        </Card>
      ))}
    </ScrollView>
  );
}
