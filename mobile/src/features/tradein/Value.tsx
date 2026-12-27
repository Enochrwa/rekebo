import type { components } from '@rekebo/api-client';
import { LISTING_GRADES, type ListingGrade } from '@rekebo/validators';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Chip, ErrorBanner, Loading, Muted, TruthLabel, useTheme } from '@/ui';

export type DeviceValue = components['schemas']['DeviceValueOut'];

/** A range with its confidence and date, or a plain statement that there is none. */
export function ValueSummary({ value }: { value: DeviceValue }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  if (value.state !== 'ok') return <Muted>{tt(value.state === 'no_model' ? 'value.noModel' : 'value.notEnough')}</Muted>;
  const ranges = [['value.resale', value.resale], ['value.tradeIn', value.trade_in]] as const;
  const top = Math.max(1, ...value.history.map((p) => p.mid));
  return (
    <View style={{ gap: 8 }}>
      <TruthLabel kind="estimated" label={tt('truth.estimated')} />
      {ranges.map(([title, r]) => r ? (
        <View key={title} style={{ gap: 2 }}>
          <Muted>{tt(title)}</Muted>
          <Text style={{ color: th.text, fontSize: 20, fontWeight: '700' }}>{tt('value.range', { low: money(r.low, 'RWF'), high: money(r.high, 'RWF') })}</Text>
          <Text style={{ color: th.text }}>{tt('value.middle', { mid: money(r.mid, 'RWF') })}</Text>
          <Text style={{ color: th.text, fontWeight: '600' }}>{tt(`value.confidence.${r.confidence}`)}</Text>
          <Muted>{tt('value.basis', { observations: r.observations, shops: r.shops, sales: r.sales })}</Muted>
          {!r.same_grade ? <Muted>{tt('value.mixed')}</Muted> : null}
        </View>
      ) : null)}
      {value.history.length > 1 ? (
        <View style={{ gap: 4 }}>
          <Muted>{tt('value.history')}</Muted>
          {value.history.map((p) => (
            <View key={p.on} style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <Text style={{ color: th.text, width: 62, fontSize: 12 }}>{p.on.slice(0, 7)}</Text>
              <View style={{ height: 8, borderRadius: 4, backgroundColor: th.primary, width: (p.mid / top) * 120 }} />
              <Text style={{ color: th.text, fontSize: 12 }}>{money(p.mid, 'RWF')}</Text>
            </View>
          ))}
        </View>
      ) : null}
      <Muted>{tt('value.asOf', { date: value.as_of })}</Muted>
    </View>
  );
}

export function ValueTracker({ deviceId }: { deviceId: string }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const [grade, setGrade] = useState<ListingGrade | null>(null);
  const q = useQuery({
    queryKey: ['my-device-value', deviceId, grade],
    queryFn: () => call(auth.client.GET('/v1/me/devices/{device_id}/value', { params: { path: { device_id: deviceId }, query: grade ? { grade } : {} } })),
  });
  return (
    <View style={{ gap: 8 }}>
      <Muted>{tt('value.intro')}</Muted>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }} accessibilityRole="radiogroup">
        <Chip label={tt('value.anyCondition')} selected={!grade} onPress={() => setGrade(null)} />
        {LISTING_GRADES.map((g) => <Chip key={g} label={tt('market.gradeN', { grade: g.toUpperCase() })} selected={grade === g} testID={`value-grade-${g}`} onPress={() => setGrade(g)} />)}
      </View>
      {q.isPending ? <Loading /> : null}
      {q.error ? <ErrorBanner error={q.error} /> : null}
      {q.data?.state ? <ValueSummary value={q.data} /> : null}
      {q.data?.paid ? <Muted>{tt('value.paid', { amount: money(q.data.paid, 'RWF') })}</Muted> : null}
    </View>
  );
}
