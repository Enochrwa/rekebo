import type { components } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { ScrollView, Text, View } from 'react-native';
import { ImpactCard } from '@/features/care/Care';
import { useAuthManager } from '@/auth/auth-provider';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Card, Heading, Loading, Muted, RetryBlock, useTheme } from '@/ui';

type Week = components['schemas']['WeekOut'];
const day = (iso: string) => new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' }).format(new Date(iso));

function WeekCard({ w }: { w: Week }) {
  const { t } = useI18n();
  const th = useTheme();
  const m = w.metrics;
  const rows: [string, string | number][] = [
    [t('summary.customers'), m.customers], [t('summary.value'), money(m.value_rwf)], [t('summary.requests'), m.requests_received],
    [t('summary.quotes'), m.quotes_sent], [t('summary.approved'), m.jobs_approved], [t('summary.collected'), m.jobs_collected],
  ];
  return (
    <Card testID={`week-${w.week_start}`}>
      <Text style={{ fontWeight: '700', color: th.text }}>{`${t('summary.week', { from: day(w.week_start), to: day(w.week_end) })}${w.finished ? '' : ` · ${t('summary.soFar')}`}`}</Text>
      {rows.map(([label, value]) => (
        <Text key={label} style={{ color: th.textMuted, paddingVertical: 6, borderTopWidth: 1, borderTopColor: th.border }}>
          {label}: <Text style={{ color: th.text, fontWeight: '700', fontSize: 18 }}>{value}</Text>
        </Text>
      ))}
      {m.median_first_quote_minutes !== null ? <Muted>{`${t('summary.speed')}: ${t('summary.minutes', { n: m.median_first_quote_minutes })}`}</Muted> : null}
      {m.rating_average !== null ? <Muted>{`${t('summary.rating')}: ${m.rating_average} ★ (${m.reviews})`}</Muted> : null}
      {m.open_disputes > 0 ? <Text style={{ color: th.danger, fontWeight: '600' }}>{t('summary.openCases', { n: m.open_disputes })}</Text> : null}
    </Card>
  );
}

export function SummaryScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const th = useTheme();
  const path = { business_id: businessId };
  const sums = useQuery({ queryKey: ['biz', businessId, 'summaries'], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/summaries', { params: { path, query: { limit: 8 } } })) });
  const attr = useQuery({ queryKey: ['biz', businessId, 'attribution', locale], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/attribution', { params: { path, query: { lang: locale } } })) });
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Heading>{t('summary.title')}</Heading>
      <Muted>{t('summary.hint')}</Muted>
      {sums.isPending ? <Loading /> : null}
      {sums.isError ? <RetryBlock error={sums.error} hasCache={false} onRetry={() => void sums.refetch()} /> : null}
      {sums.data ? <WeekCard w={sums.data.current} /> : null}
      {attr.data ? (
        <View style={{ gap: 6 }}>
          <Text accessibilityRole="header" style={{ fontWeight: '700', color: th.text }}>{t('summary.attribution.title')}</Text>
          <Muted>{t('summary.attribution.hint')}</Muted>
          <Text style={{ color: th.text }}>{`${attr.data.platform_jobs} ${t('summary.attribution.platform')} · ${money(attr.data.platform_value_rwf)}`}</Text>
          <Text style={{ color: th.text }}>{`${attr.data.shop_owned_jobs} ${t('summary.attribution.shopOwned')} · ${money(attr.data.shop_owned_value_rwf)}`}</Text>
          {attr.data.jobs.map((j) => <Muted key={j.ticket_id}>{`#${j.ticket_code} · ${j.item} · ${day(j.approved_at)} · ${t(j.attribution === 'platform' ? 'summary.attribution.platformTag' : 'summary.attribution.shopOwnedTag')}`}</Muted>)}
        </View>
      ) : null}
      <Text accessibilityRole="header" style={{ fontWeight: '700', color: th.text }}>{t('summary.history')}</Text>
      {sums.isSuccess && sums.data.weeks.length === 0 ? <Muted>{t('summary.noHistory')}</Muted> : null}
      {sums.data?.weeks.map((w) => <WeekCard key={w.id ?? w.week_start} w={w} />)}
      <ImpactCard businessId={businessId} />
    </ScrollView>
  );
}
