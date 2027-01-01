import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Text } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, ErrorBanner, Heading, Loading, Muted, RetryBlock, SwitchRow, useTheme } from '@/ui';
import type { Lang } from './FeedScreen';

type Consent = components['schemas']['MarketingConsentOut'];
type Channel = Consent['channels'][number]['channel'];

/** Every switch starts where the person last left it; nothing is turned on for them. */
function Choices({ data }: { data: Consent }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [chosen, setChosen] = useState<Channel[]>(data.channels.filter((c) => c.granted).map((c) => c.channel));
  const [night, setNight] = useState(data.channels.some((c) => c.granted && c.night_allowed));
  const save = useMutation({
    mutationFn: (channels: Channel[]) =>
      call(auth.client.PUT('/v1/me/marketing-consent', {
        body: { channels, night_allowed: channels.length > 0 && night, version: data.version, lang: data.lang as Lang },
      })),
    onSuccess: (next) => {
      setChosen(next.channels.filter((c) => c.granted).map((c) => c.channel));
      qc.setQueryData(['offers-consent', locale], next);
    },
  });
  return (
    <>
      <Text style={{ color: th.text, fontSize: 16 }}>{data.text}</Text>
      {data.channels.map((c) => (
        <SwitchRow
          key={c.channel}
          label={t(`social.channel.${c.channel}`)}
          value={chosen.includes(c.channel)}
          disabled={!data.phone_available}
          onValueChange={(on) => { save.reset(); setChosen((all) => (on ? [...all, c.channel] : all.filter((x) => x !== c.channel))); }}
        />
      ))}
      <SwitchRow label={data.night_text} value={night} disabled={chosen.length === 0} onValueChange={(v) => { save.reset(); setNight(v); }} />
      {data.phone_available ? null : <Banner>{t('social.noPhone')}</Banner>}
      {save.error ? <ErrorBanner error={save.error} /> : null}
      {save.isSuccess ? <Banner kind="success">{t(save.variables.length ? 'social.saved' : 'social.stopped')}</Banner> : null}
      <Button title={t('social.save')} loading={save.isPending} onPress={() => save.mutate(chosen)} testID="offers-save" />
      {data.channels.some((c) => c.granted) ? <Button title={t('social.stopAll')} variant="secondary" onPress={() => save.mutate([])} testID="offers-stop" /> : null}
    </>
  );
}

export function OffersScreen() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const consent = useQuery({
    queryKey: ['offers-consent', locale],
    queryFn: () => call(auth.client.GET('/v1/me/marketing-consent', { params: { query: { lang: locale as Lang } } })),
  });
  const data = consent.data;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Muted>{t('social.offersIntro')}</Muted>
      {consent.isPending ? <Loading /> : null}
      {consent.isError ? <RetryBlock error={consent.error} onRetry={() => void consent.refetch()} /> : null}
      {data && !data.offers_enabled ? <Banner>{t('social.notYet')}</Banner> : null}
      {data ? <Choices data={data} /> : null}
      {data?.history.length ? <Heading>{t('social.record')}</Heading> : null}
      {data?.history.map((h, i) => (
        <Muted key={i}>
          {t(h.revoked_at ? 'social.revoked' : 'social.agreed', { channel: t(`social.channel.${h.channel}`), date: h.granted_at.slice(0, 10), end: h.revoked_at?.slice(0, 10) ?? '' })}
        </Muted>
      ))}
    </ScrollView>
  );
}
