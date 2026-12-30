import { useQuery } from '@tanstack/react-query';
import { Text } from 'react-native';
import { Screen, useFleet } from '@/features/fleet/common';
import { call } from '@/lib/call';
import { Card, Loading, Muted, RetryBlock } from '@/ui';

const pct = (v: number | null | undefined) => (v == null ? '—' : `${v}%`);

/** Sauti pilot numbers and the Stage 8 data gates. Counts only. */
export function SautiScreen() {
  const { t, auth, th } = useFleet();
  const pilot = useQuery({ queryKey: ['admin', 'sauti'], queryFn: () => call(auth.client.GET('/v1/admin/voice/pilot', { params: { query: { days: 30 } } })) });
  const ready = useQuery({ queryKey: ['admin', 'readiness'], queryFn: () => call(auth.client.GET('/v1/admin/readiness')) });
  const p = pilot.data;
  const bold = { color: th.text, fontWeight: '700' } as const;
  return (
    <Screen>
      {pilot.isPending ? <Loading /> : null}
      {pilot.isError ? <RetryBlock error={pilot.error} hasCache={!!p} onRetry={() => void pilot.refetch()} /> : null}
      {p ? (
        <Card testID="sauti-pilot">
          {!p.enabled ? <Muted>{t('sauti.off')}</Muted> : null}
          <Text style={bold}>{t(`sauti.verdict_${p.verdict}`)}</Text>
          <Muted>{`${t('sauti.attempts', { days: 30 })}: ${p.attempts}`}</Muted>
          <Muted>{`${t('sauti.understood')}: ${pct(p.understood_pct)}`}</Muted>
          <Muted>{`${t('sauti.sent')}: ${p.submitted} · ${t('sauti.clean')}: ${pct(p.clean_pct)}`}</Muted>
          <Muted>{`${t('sauti.latency')}: ${p.p95_ms ?? '—'}`}</Muted>
          <Muted>{`${t('sauti.corrections')}: ${Object.entries(p.corrections).map(([k, v]) => `${t(`sauti.field_${k}`)} ${v}`).join(' · ')}`}</Muted>
        </Card>
      ) : null}
      {ready.data ? (
        <Card testID="sauti-readiness">
          <Text style={bold}>{t('sauti.readiness')}</Text>
          {ready.data.gates.map((g) => (
            <Muted key={g.code}>{`${t(`sauti.gate_${g.code}`, { count: ready.data.model_min_devices })}: ${g.value} / ${g.target} · ${t(g.met ? 'sauti.met' : 'sauti.notMet')}`}</Muted>
          ))}
        </Card>
      ) : null}
    </Screen>
  );
}
