import { useQuery } from '@tanstack/react-query';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { ChainBadge, Timeline } from '@/features/devices/Timeline';
import { ValueSummary } from '@/features/tradein/Value';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Card, Heading, Loading, Muted, RetryBlock, useTheme } from '@/ui';

/** Links that open the app (S9-04): read-only pages for a Device Passport, a Technician Passport
 * and a time-limited share. They need no sign-in; the server decides what each may show. */
type Lang = 'rw' | 'en' | 'fr';

function Missing({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const { t } = useI18n();
  const status = (error as { status?: number } | null)?.status;
  if (status === 404 || status === 410) return <Banner kind="error">{t('link.notFound')}</Banner>;
  return <RetryBlock error={error} onRetry={onRetry} />;
}

function Shell({ children }: { children: React.ReactNode }) {
  const th = useTheme();
  return <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>{children}</ScrollView>;
}

export function PublicPassportScreen({ code }: { code: string }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const q = useQuery({
    queryKey: ['public-passport', code, locale],
    retry: false,
    queryFn: () => call(auth.client.GET('/v1/public/p/{code}', { params: { path: { code }, query: { lang: locale as Lang } } })),
  });
  if (q.isPending) return <Loading />;
  if (q.isError) return <Shell><Missing error={q.error} onRetry={() => void q.refetch()} /></Shell>;
  const d = q.data;
  return (
    <Shell>
      <Heading>{[d.brand, d.model_name].filter(Boolean).join(' ') || d.category}</Heading>
      <Muted>{`${d.category} · ${t('link.registered', { month: d.registered_month })}`}</Muted>
      <ChainBadge chain={d.chain} />
      {d.history_hidden ? <Banner>{t('link.hidden')}</Banner> : <Timeline events={d.events} />}
    </Shell>
  );
}

export function SharedPassportScreen({ token }: { token: string }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const q = useQuery({
    queryKey: ['shared-passport', token, locale],
    retry: false,
    queryFn: () => call(auth.client.GET('/v1/public/shared/{token}', { params: { path: { token }, query: { lang: locale as Lang } } })),
  });
  const resale = useQuery({
    queryKey: ['shared-passport-value', token],
    retry: false,
    enabled: !!q.data?.scope.includes('value'),
    queryFn: () => call(auth.client.GET('/v1/public/shared/{token}/value', { params: { path: { token } } })),
  });
  if (q.isPending) return <Loading />;
  if (q.isError) return <Shell><Missing error={q.error} onRetry={() => void q.refetch()} /></Shell>;
  const d = q.data;
  const ends = [d.imei_last4 ? t('link.imeiEnd', { n: d.imei_last4 }) : null, d.serial_last4 ? t('link.serialEnd', { n: d.serial_last4 }) : null].filter(Boolean);
  return (
    <Shell>
      <Heading>{[d.brand, d.model_name].filter(Boolean).join(' ') || d.category}</Heading>
      <Muted>{[d.category, ...ends].join(' · ')}</Muted>
      <Muted>{t('link.expires', { date: new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(d.expires_at)) })}</Muted>
      <ChainBadge chain={d.chain} />
      {resale.data ? <ValueSummary value={resale.data.value} /> : null}
      {resale.data && resale.data.shop_records !== null ? <Muted>{t('value.shopRecords', { count: resale.data.shop_records })}</Muted> : null}
      <Timeline events={d.events} />
    </Shell>
  );
}

export function PublicTechnicianScreen({ code }: { code: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const q = useQuery({
    queryKey: ['public-technician', code, locale],
    retry: false,
    queryFn: () => call(auth.client.GET('/v1/public/t/{code}', { params: { path: { code }, query: { lang: locale as Lang } } })),
  });
  if (q.isPending) return <Loading />;
  if (q.isError) return <Shell><Missing error={q.error} onRetry={() => void q.refetch()} /></Shell>;
  const d = q.data;
  const row = (title: string, items: readonly string[]) => (items.length ? <Muted>{`${title}: ${items.join(', ')}`}</Muted> : null);
  return (
    <Shell>
      <Heading>{d.display_name}</Heading>
      {d.headline ? <Text style={{ color: th.text, fontSize: 16 }}>{d.headline}</Text> : null}
      {d.bio ? <Text style={{ color: th.text }}>{d.bio}</Text> : null}
      {d.rating ? <Muted>{t('link.rating', { avg: d.rating.average, n: d.rating.count })}</Muted> : null}
      <Muted>{t('link.jobs', { n: d.jobs.total })}</Muted>
      {row(t('link.skills'), d.skills)}
      {row(t('link.languages'), d.languages)}
      {row(t('link.shops'), d.shops.map((s) => s.name))}
      {d.credentials.length > 0 ? (
        <Card>
          <Text style={{ color: th.text, fontWeight: '700' }}>{t('link.credentials')}</Text>
          {d.credentials.map((c) => <Muted key={c.id}>{`${c.title} · ${c.issuer}${c.year ? ` · ${c.year}` : ''}`}</Muted>)}
        </Card>
      ) : null}
      {d.endorsements.length > 0 ? (
        <View style={{ gap: 4 }}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{t('link.endorsedBy')}</Text>
          {d.endorsements.map((e) => <Muted key={e.shop.slug}>{e.shop.name}</Muted>)}
        </View>
      ) : null}
    </Shell>
  );
}
