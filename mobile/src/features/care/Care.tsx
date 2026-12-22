import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { uploadReceipt, type T } from '@/features/devices/model';
import { PhotoStrip, type Photo } from '@/features/shop/PhotoStrip';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, Chip, ErrorBanner, Muted, SwitchRow, TextField, TruthLabel, useTheme } from '@/ui';

type Lang = 'rw' | 'en' | 'fr';

/** The owner's private screenshot. The link is short lived, so it is only drawn on request. */
function Screenshot({ url }: { url: string }) {
  const { t } = useI18n();
  const [shown, setShown] = useState(false);
  return (
    <View style={{ gap: 6 }}>
      <Button variant="ghost" title={t('care.check.viewScreenshot')} onPress={() => setShown((x) => !x)} testID="view-screenshot" />
      {shown ? <Image source={{ uri: url }} accessibilityLabel={t('care.check.viewScreenshot')} resizeMode="contain" style={{ width: '100%', height: 420 }} testID="screenshot" /> : null}
    </View>
  );
}

function Title({ children }: { children: string }) {
  const th = useTheme();
  return <Text accessibilityRole="header" style={{ color: th.text, fontSize: 18, fontWeight: '700', marginTop: 8 }}>{children}</Text>;
}

/** S12-03: the questions come from the server; only their words live in the app. */
export function GuidedCheck({ deviceId }: { deviceId: string }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [photos, setPhotos] = useState<Photo[]>([]);
  const path = { device_id: deviceId };
  const questions = useQuery({ queryKey: ['health-questions'], staleTime: 3_600_000, queryFn: () => call(auth.client.GET('/v1/health-questions')) });
  const history = useQuery({ queryKey: ['health-checks', deviceId], queryFn: () => call(auth.client.GET('/v1/me/devices/{device_id}/health-checks', { params: { path } })) });
  const run = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/me/devices/{device_id}/health-checks', { params: { path }, body: { answers, screenshot_media_id: photos[0]?.id ?? null } })),
    onSuccess: () => {
      setAnswers({});
      setPhotos([]);
      void qc.invalidateQueries({ queryKey: ['health-checks', deviceId] });
      void qc.invalidateQueries({ queryKey: ['my-device', deviceId] });
    },
  });
  const latest = run.data ?? (Array.isArray(history.data) ? history.data[0] : undefined);
  return (
    <View style={{ gap: 10 }} testID="guided-check">
      <Title>{t('care.check.title')}</Title>
      <Muted>{t('care.check.hint')}</Muted>
      {(Array.isArray(questions.data) ? questions.data : []).map((q) => (
        <View key={q.id} style={{ gap: 6 }}>
          <Text accessibilityRole="header" style={{ color: th.text }}>{tt(`care.check.q.${q.id}`)}</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {q.answers.map((a) => <Chip key={a} label={tt(`care.check.a.${a}`)} selected={answers[q.id] === a} onPress={() => setAnswers((x) => ({ ...x, [q.id]: a }))} />)}
          </View>
        </View>
      ))}
      <PhotoStrip photos={photos} onChange={setPhotos} purpose="evidence" max={1} label={t('care.check.screenshot')} upload={(uri, mime) => uploadReceipt(auth, uri, mime)} />
      <Muted>{t('care.check.screenshotHint')}</Muted>
      {run.error ? <ErrorBanner error={run.error} /> : null}
      <Button title={t('care.check.submit')} loading={run.isPending} disabled={Object.keys(answers).length === 0} onPress={() => run.mutate()} testID="check-submit" />
      {latest?.overall ? (
        <View style={{ gap: 6 }} testID="check-result">
          <Banner kind={latest.overall === 'act' ? 'error' : latest.overall === 'good' ? 'success' : 'info'}>{tt(`care.check.result.${latest.overall}`)}</Banner>
          <TruthLabel kind={latest.truth_label ?? 'reported'} label={tt(`truth.${latest.truth_label ?? 'reported'}`)} />
          {latest.findings?.map((f) => <Text key={f.code} style={{ color: th.text }}>{`• ${tt(`care.check.finding.${f.code}`)}`}</Text>)}
          {latest.screenshot_url ? <Screenshot url={latest.screenshot_url} /> : null}
          {latest.overall !== 'good' ? <Button variant="secondary" title={t('care.check.findShop')} onPress={() => push(router, '/request')} testID="check-find-shop" /> : null}
        </View>
      ) : null}
    </View>
  );
}

export function KnowMyDevice({ deviceId }: { deviceId: string }) {
  const { t, locale } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const q = useQuery({
    queryKey: ['know', deviceId, locale],
    queryFn: () => call(auth.client.GET('/v1/me/devices/{device_id}/know', { params: { path: { device_id: deviceId }, query: { lang: locale as Lang } } })),
  });
  const p = q.data;
  if (!p?.slug) return null;
  const line = (text: string) => <Text key={text} style={{ color: th.text }}>{`• ${text}`}</Text>;
  const lists = [['strengths', p.strengths], ['limits', p.limits], ['issues', p.common_issues], ['care', p.care_tips]] as const;
  return (
    <View style={{ gap: 6 }} testID="know-device">
      <Title>{t('care.know.title')}</Title>
      <TruthLabel kind={p.truth_label} label={tt(`truth.${p.truth_label}`)} />
      {p.source_note ? <Muted>{tt('care.know.source', { source: p.source_note })}</Muted> : null}
      {p.support_until ? <Muted>{tt('care.know.supportUntil', { date: p.support_until })}</Muted> : null}
      {p.specs.map((s) => <Text key={s.label} style={{ color: th.text }}>{`${s.label}: ${s.value}`}</Text>)}
      {lists.map(([key, items]) => (items.length ? (
        <View key={key} style={{ gap: 2 }}>
          <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{tt(`care.know.${key}`)}</Text>
          {items.map(line)}
        </View>
      ) : null))}
      {p.repair_stats ? (
        <View style={{ gap: 2 }}>
          <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{t('care.know.stats')}</Text>
          <TruthLabel kind={p.repair_stats.truth_label} label={tt(`truth.${p.repair_stats.truth_label}`)} />
          <Muted>{tt('care.know.statsTotal', { count: p.repair_stats.devices_repaired })}</Muted>
          {p.repair_stats.components.map((c) => line(tt('care.know.statsLine', { component: tt(`passport.component.${c.component}`), count: c.devices })))}
        </View>
      ) : null}
    </View>
  );
}

/** S12-04: everything is off until the person switches it on. */
export function Reminders() {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const prefs = useQuery({ queryKey: ['reminder-prefs'], queryFn: () => call(auth.client.GET('/v1/me/reminder-preferences')) });
  const list = useQuery({ queryKey: ['reminders'], queryFn: () => call(auth.client.GET('/v1/me/reminders')) });
  const [days, setDays] = useState('');
  const [lead, setLead] = useState('');
  const save = useMutation({
    mutationFn: (body: { warranty?: boolean; battery?: boolean; battery_interval_days?: number; warranty_lead_days?: number }) => call(auth.client.PUT('/v1/me/reminder-preferences', { body })),
    onSuccess: (p) => { qc.setQueryData(['reminder-prefs'], p); setDays(''); setLead(''); void qc.invalidateQueries({ queryKey: ['reminders'] }); },
  });
  const dismiss = useMutation({
    mutationFn: async (id: string) => { await auth.client.POST('/v1/me/reminders/{reminder_id}/dismiss', { params: { path: { reminder_id: id } } }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['reminders'] }),
  });
  const p = prefs.data;
  if (typeof p?.battery !== 'boolean') return prefs.error ? <ErrorBanner error={prefs.error} /> : null;
  const n = Number(days);
  const l = Number(lead);
  return (
    <View style={{ gap: 10 }} testID="reminders">
      <Title>{t('care.reminders.title')}</Title>
      <Muted>{t('care.reminders.intro')}</Muted>
      {(Array.isArray(list.data) ? list.data : []).map((r) => {
        const text = r.kind === 'warranty_expiry'
          ? tt('care.reminders.warrantyDue', { device: r.device, date: r.expires_on ?? '' })
          : tt('care.reminders.batteryDue', { device: r.device, date: r.due_at.slice(0, 10) });
        return (
          <View key={r.id} style={{ gap: 4 }}>
            <Card label={text} onPress={() => push(router, `/devices/${r.device_id}`)}><Muted>{text}</Muted></Card>
            <Button variant="ghost" title={t('care.reminders.dismiss')} onPress={() => dismiss.mutate(r.id)} testID={`dismiss-${r.id}`} />
          </View>
        );
      })}
      <SwitchRow label={t('care.reminders.warranty')} value={p.warranty} disabled={save.isPending} onValueChange={(warranty) => save.mutate({ warranty })} />
      {p.warranty ? (
        <>
          <TextField label={t('care.reminders.lead')} value={lead || String(p.warranty_lead_days)} onChangeText={setLead} keyboardType="number-pad" maxLength={2} testID="lead-days" />
          <Button variant="secondary" title={t('care.reminders.save')} disabled={!(l >= 1 && l <= 60)} loading={save.isPending} onPress={() => save.mutate({ warranty_lead_days: l })} testID="save-lead" />
        </>
      ) : null}
      <SwitchRow label={t('care.reminders.battery')} value={p.battery} disabled={save.isPending} onValueChange={(battery) => save.mutate({ battery })} />
      {p.battery ? (
        <>
          <TextField label={t('care.reminders.interval')} value={days || String(p.battery_interval_days)} onChangeText={setDays} keyboardType="number-pad" maxLength={3} />
          <Button variant="secondary" title={t('care.reminders.save')} disabled={!(n >= 30 && n <= 365)} loading={save.isPending} onPress={() => save.mutate({ battery_interval_days: n })} />
        </>
      ) : null}
      {save.error ? <ErrorBanner error={save.error} /> : null}
    </View>
  );
}

export function ImpactCard({ businessId }: { businessId?: string }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const q = useQuery({
    queryKey: ['impact', businessId ?? 'me'],
    queryFn: () => businessId
      ? call(auth.client.GET('/v1/businesses/{business_id}/impact', { params: { path: { business_id: businessId } } }))
      : call(auth.client.GET('/v1/me/impact')),
  });
  const i = q.data;
  if (!i?.truth_label) return null;
  return (
    <View style={{ gap: 4 }} testID="impact">
      <Title>{t('care.impact.title')}</Title>
      <TruthLabel kind={i.truth_label} label={tt(`truth.${i.truth_label}`)} />
      <Muted>{i.devices ? tt('care.impact.figure', { devices: i.devices, kg: ((i.grams ?? 0) / 1000).toFixed(1) }) : t('care.impact.none')}</Muted>
      <Muted>{tt('care.impact.method', { version: i.method_version })}</Muted>
    </View>
  );
}
