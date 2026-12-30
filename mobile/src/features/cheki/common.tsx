import type { components } from '@rekebo/api-client';
import { Image, Text, View } from 'react-native';
import { day, useFleet } from '@/features/fleet/common';
import { money } from '@/features/quotes/model';
import { Banner, Card, Muted, TruthLabel } from '@/ui';

export type Inspection = components['schemas']['InspectionOut'];
export type Report = components['schemas']['InspectionReportOut'];
export const rwf = (amount: number) => money(amount, 'RWF');

export function ReportCard({ report: r }: { report: Report }) {
  const { t, th } = useFleet();
  return (
    <Card testID="cheki-report">
      <Text style={{ color: th.text, fontWeight: '700', fontSize: 20 }}>{`${t(`cheki.result.${r.result}`)} · ${t('cheki.grade', { grade: r.grade.toUpperCase() })}`}</Text>
      <TruthLabel kind="inspected" label={t('truth.inspected')} />
      {r.voided ? <Banner kind="error">{t('cheki.voided')}</Banner> : !r.current ? <Banner kind="info">{t('cheki.outdated')}</Banner> : null}
      <Muted>{`${r.title} · ${t(r.identity_match ? 'cheki.matches' : 'cheki.mismatch')}`}</Muted>
      {r.items.map((i) => <Text key={i.key} style={{ color: th.text }}>{`${i.answer ? t(`cheki.answer.${i.answer}`) : '—'} · ${i.label}`}</Text>)}
      {r.photos?.length ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {r.photos.map((p, i) => <Image key={p.id} source={{ uri: p.url }} accessibilityLabel={t('cheki.photo', { n: i + 1 })} style={{ width: 96, height: 96, borderRadius: 8 }} />)}
        </View>
      ) : r.photo_count ? <Muted>{t('cheki.photoCount', { count: r.photo_count })}</Muted> : null}
      {r.summary ? <Text style={{ color: th.text }}>{r.summary}</Text> : null}
      <Muted>{t('cheki.inspector', { name: r.inspector.display_name })}</Muted>
      <Muted>{t('cheki.record', { reports: r.inspector.record.reports, passed: r.inspector.record.audits_passed, failed: r.inspector.record.audits_failed })}</Muted>
      <Muted>{`${t('cheki.verify', { code: r.code })} · ${t('cheki.validUntil', { date: day(r.valid_until) })}`}</Muted>
    </Card>
  );
}
