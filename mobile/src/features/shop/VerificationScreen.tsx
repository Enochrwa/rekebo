import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, TierBadge, useTheme } from '@/ui';
import { PhotoStrip, type Photo } from './PhotoStrip';

export const MIN_EVIDENCE = 2;

export function VerificationScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId };
  const status = useQuery({
    queryKey: ['verification', businessId],
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/verification', { params: { path } })),
  });
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [note, setNote] = useState('');
  const refresh = () => qc.invalidateQueries({ queryKey: ['verification', businessId] });

  const request = useMutation({
    mutationFn: () =>
      call(auth.client.POST('/v1/businesses/{business_id}/verification-requests', {
        params: { path },
        body: { evidence_media_ids: photos.map((p) => p.id), note: note.trim() || null },
      })),
    onSuccess: async () => { setPhotos([]); setNote(''); await refresh(); },
  });
  const withdraw = useMutation({
    mutationFn: (requestId: string) =>
      call(auth.client.DELETE('/v1/businesses/{business_id}/verification-requests/{request_id}', { params: { path: { ...path, request_id: requestId } } })),
    onSuccess: () => refresh(),
  });

  if (status.isPending) return <Loading />;
  if (status.isError && !status.data) return <RetryBlock error={status.error} onRetry={() => void status.refetch()} />;
  const v = status.data!;
  const date = (s: string) => new Date(s).toLocaleDateString(locale);

  return (
    <ScrollView
      style={{ backgroundColor: th.surface }}
      contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 64 }}
      keyboardShouldPersistTaps="handled"
      refreshControl={<RefreshControl refreshing={status.isRefetching} onRefresh={() => void status.refetch()} />}
    >
      <Banner>{t('mobile.verification.byPerson')}</Banner>
      <View style={{ gap: 6 }}>
        <Heading>{t('mobile.verification.current')}</Heading>
        <TierBadge tier={v.tier} />
        {v.tier_since ? <Muted>{t('mobile.verification.since', { date: date(v.tier_since) })}</Muted> : null}
      </View>

      {v.open_request ? (
        <Card testID="open-request">
          <Text style={{ color: th.text, fontWeight: '700' }}>{t('mobile.verification.openTitle')}</Text>
          <Muted>{t(`mobile.verification.status.${v.open_request.status}`)} · {t('mobile.verification.evidenceCount', { count: v.open_request.evidence_count })}</Muted>
          {withdraw.isError ? <ErrorBanner error={withdraw.error} /> : null}
          <Button title={t('mobile.verification.withdraw')} variant="secondary" loading={withdraw.isPending} onPress={() => withdraw.mutate(v.open_request!.id)} testID="withdraw" />
        </Card>
      ) : v.tier === 'trusted' ? null : (
        <View style={{ gap: 12 }}>
          <Heading>{t('mobile.verification.requestTitle')}</Heading>
          <Muted>{t('mobile.verification.evidenceHelp', { min: MIN_EVIDENCE })}</Muted>
          <PhotoStrip photos={photos} onChange={setPhotos} purpose="evidence" max={10} label={t('mobile.verification.evidence')} />
          <TextField label={t('mobile.verification.note')} value={note} onChangeText={setNote} multiline maxLength={500} />
          {request.isError ? <ErrorBanner error={request.error} /> : null}
          {photos.length < MIN_EVIDENCE ? <Muted>{t('mobile.verification.needMore', { count: MIN_EVIDENCE - photos.length })}</Muted> : null}
          <Button title={t('mobile.verification.submit')} disabled={photos.length < MIN_EVIDENCE} loading={request.isPending} onPress={() => request.mutate()} testID="verification-submit" />
        </View>
      )}

      <Heading>{t('mobile.verification.history')}</Heading>
      {v.events.length === 0 && v.requests.length === 0 ? <Muted>{t('mobile.verification.noHistory')}</Muted> : null}
      {v.events.map((e) => (
        <Muted key={e.id}>{date(e.at)} · {t(`mobile.tier.${e.from_tier}`)} → {t(`mobile.tier.${e.to_tier}`)}</Muted>
      ))}
      {v.requests.map((r) => (
        <Muted key={r.id}>{date(r.created_at)} · {t(`mobile.tier.${r.requested_tier}`)} · {t(`mobile.verification.status.${r.status}`)}</Muted>
      ))}
    </ScrollView>
  );
}
