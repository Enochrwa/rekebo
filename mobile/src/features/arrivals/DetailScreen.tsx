import { useMutation, useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import type { Lang } from '@/features/social/FeedScreen';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Chip, ErrorBanner, Loading, Muted, RetryBlock, useTheme } from '@/ui';
import { Discussion } from '@/features/community/Discussion';
import { ArrivalCard } from './ArrivalCard';
import { useWatches } from './model';

const REASONS = ['spam', 'scam', 'offensive', 'not_true', 'other'] as const;

function Report({ id }: { id: string }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const [open, setOpen] = useState(false);
  const send = useMutation({
    mutationFn: (reason: (typeof REASONS)[number]) => call<unknown>(auth.client.POST('/v1/arrivals/{arrival_id}/reports', { params: { path: { arrival_id: id } }, body: { reason } })),
  });
  if (send.isSuccess) return <Banner kind="success">{t('social.reportSent')}</Banner>;
  if (!open) return <Button title={t('arrivals.report')} variant="ghost" onPress={() => setOpen(true)} testID="arrival-report" />;
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {REASONS.map((r) => <Chip key={r} label={t(`social.reason.${r}`)} onPress={() => send.mutate(r)} testID={`report-${r}`} />)}
      {send.error ? <ErrorBanner error={send.error} /> : null}
    </View>
  );
}

export function DetailScreen({ id }: { id: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const lang = locale as Lang;
  const { toggle, find } = useWatches(lang);
  const item = useQuery({ queryKey: ['arrival', id, lang], retry: false, queryFn: () => call(auth.client.GET('/v1/public/arrivals/{arrival_id}', { params: { path: { arrival_id: id }, query: { lang } } })) });
  const a = item.data;
  const watch = a ? find(a.id) : undefined;
  return (
    <ScrollView keyboardShouldPersistTaps="handled" style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      {item.isPending ? <Loading /> : null}
      {item.isError ? <RetryBlock error={item.error} onRetry={() => void item.refetch()} /> : null}
      {a ? (
        <>
          <ArrivalCard item={a} open={false} />
          {a.device_model_name ? <Muted>{a.device_model_name}</Muted> : null}
          {a.description ? <Text style={{ color: th.text }}>{a.description}</Text> : null}
          {toggle.error ? <ErrorBanner error={toggle.error} /> : null}
          {a.availability === 'upcoming' ? (
            <Button title={t(watch?.reminder ? 'arrivals.notifying' : 'arrivals.notifyMe')} loading={toggle.isPending} onPress={() => toggle.mutate({ id: a.id, kind: 'reminder', on: !watch?.reminder })} testID="arrival-notify" />
          ) : null}
          <Button title={t(watch?.saved ? 'arrivals.saved' : 'arrivals.save')} variant="secondary" onPress={() => toggle.mutate({ id: a.id, kind: 'saved', on: !watch?.saved })} testID="arrival-save" />
          <Muted>{t('arrivals.saveHint')}</Muted>
          <Button title={`${t('arrivals.visitShop')}: ${a.shop.name}`} variant="secondary" onPress={() => push(router, `/s/${a.shop.slug}`)} testID="arrival-shop" />
          <Report id={a.id} />
          <Discussion kind="arrival" id={a.id} title={a.title} />
        </>
      ) : null}
    </ScrollView>
  );
}
