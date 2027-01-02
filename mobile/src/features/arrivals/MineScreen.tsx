import type { components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { ScrollView } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import type { Lang } from '@/features/social/FeedScreen';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, ErrorBanner, Heading, Loading, Muted, SwitchRow, useTheme } from '@/ui';
import { ArrivalCard } from './ArrivalCard';
import { useWatches } from './model';

type Preferences = components['schemas']['PreferencesIO'];
const SWITCHES = [['follow_alerts', 'arrivals.followAlerts'], ['push_new', 'arrivals.pushNew'], ['upgrade_suggestions', 'arrivals.upgradeSuggestions']] as const;

function Alerts() {
  const { t } = useI18n();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const prefs = useQuery({ queryKey: ['arrival-preferences'], queryFn: () => call(auth.client.GET('/v1/me/arrivals/preferences')) });
  const save = useMutation({
    mutationFn: (body: Preferences) => call(auth.client.PUT('/v1/me/arrivals/preferences', { body })),
    onSuccess: (saved) => {
      qc.setQueryData(['arrival-preferences'], saved);
      return qc.invalidateQueries({ queryKey: ['arrival-upgrades'] });
    },
  });
  const value = prefs.data;
  const error = prefs.error ?? save.error;
  return (
    <>
      <Heading>{t('arrivals.settings')}</Heading>
      {error ? <ErrorBanner error={error} /> : null}
      {value ? SWITCHES.map(([key, text]) => <SwitchRow key={key} label={t(text)} value={value[key]} disabled={save.isPending} onValueChange={(v) => save.mutate({ ...value, [key]: v })} />) : <Loading />}
      <Muted>{t('arrivals.capsNote')}</Muted>
    </>
  );
}

export function MineScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const lang = locale as Lang;
  const { list, toggle } = useWatches(lang);
  const upgrades = useQuery({ queryKey: ['arrival-upgrades', lang], queryFn: () => call(auth.client.GET('/v1/me/arrivals/upgrades', { params: { query: { lang } } })) });
  const followed = useInfiniteQuery({
    queryKey: ['followed-arrivals', lang],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(auth.client.GET('/v1/me/arrivals', { params: { query: { lang, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = followed.data?.pages.flatMap((p) => p.items) ?? [];
  const error = list.error ?? toggle.error ?? followed.error ?? upgrades.error;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      {error ? <ErrorBanner error={error} /> : null}
      {upgrades.data?.items.length ? <Heading>{t('arrivals.upgradeTitle')}</Heading> : null}
      {upgrades.data?.items.map((u) => (
        <ArrivalCard key={`${u.device_id}-${u.arrival.id}`} item={u.arrival}>
          <Muted>{t('arrivals.upgradeFor', { device: u.device_name })}</Muted>
          <Button title={t('arrivals.tradeIn', { device: u.device_name })} variant="secondary" onPress={() => push(router, `/trade-ins/new?device=${u.device_id}`)} testID={`upgrade-trade-${u.device_id}`} />
        </ArrivalCard>
      ))}
      <Heading>{t('arrivals.savedTitle')}</Heading>
      {list.isPending ? <Loading /> : null}
      {list.data && list.data.items.length === 0 ? <Muted>{t('arrivals.savedEmpty')}</Muted> : null}
      {list.data?.items.map((a) => (
        <ArrivalCard key={a.id} item={a}>
          {a.reminder && a.availability === 'upcoming' ? <Button title={t('arrivals.notifying')} variant="ghost" onPress={() => toggle.mutate({ id: a.id, kind: 'reminder', on: false })} /> : null}
          {a.saved ? <Button title={t('arrivals.saved')} variant="ghost" onPress={() => toggle.mutate({ id: a.id, kind: 'saved', on: false })} testID={`unsave-${a.id}`} /> : null}
        </ArrivalCard>
      ))}
      <Heading>{t('arrivals.fromFollowed')}</Heading>
      {followed.isSuccess && items.length === 0 ? <Muted>{t('arrivals.followingEmpty')}</Muted> : null}
      {items.map((a) => <ArrivalCard key={a.id} item={a} />)}
      {followed.hasNextPage ? <Button variant="secondary" title={t('arrivals.loadMore')} onPress={() => void followed.fetchNextPage()} /> : null}
      <Alerts />
    </ScrollView>
  );
}
