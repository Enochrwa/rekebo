import { ApiError } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Share, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { StepUp } from '@/features/security/Mfa';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';

const day = (iso: string | null | undefined) => (iso ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(iso)) : '');

export function PrivacyScreen() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const [typed, setTyped] = useState('');
  const key = ['me', 'privacy'];
  const q = useQuery({ queryKey: key, refetchInterval: (s) => (s.state.data?.export?.status === 'queued' ? 4000 : false), queryFn: () => call(auth.client.GET('/v1/me/privacy')) });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const ask = useMutation({ mutationFn: () => call(auth.client.POST('/v1/me/data-export')), onSuccess: refresh });
  const erase = useMutation({ mutationFn: () => call(auth.client.POST('/v1/me/delete', { body: { confirm: 'DELETE' } })), onSuccess: () => { setConfirming(false); setTyped(''); return refresh(); } });
  const undo = useMutation({ mutationFn: () => call(auth.client.DELETE('/v1/me/delete')), onSuccess: refresh });
  const send = useMutation({
    mutationFn: async (id: string) => {
      const r = await auth.client.GET('/v1/me/data-export/{export_id}/download', { params: { path: { export_id: id } }, parseAs: 'text' });
      if (!r.response.ok) {
        const raw: unknown = r.error;
        const body = (typeof raw === 'string' ? JSON.parse(raw || '{}') : (raw ?? {})) as Record<string, unknown>;
        throw new ApiError(r.response.status, String(body['code'] ?? 'unknown'), body);
      }
      await Share.share({ message: String(r.data ?? ''), title: 'rekebo-my-data.json' });
    },
  });
  const d = q.data;
  const err = [ask.error, erase.error, undo.error, send.error].find(Boolean);
  const needsStepUp = err instanceof ApiError && err.code === 'mfa.step_up_required';
  if (q.isPending) return <Loading />;
  if (q.isError || !d) return <ScrollView contentContainerStyle={{ padding: 16 }}><RetryBlock error={q.error} hasCache={false} onRetry={() => void q.refetch()} /></ScrollView>;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('privacy.title')}</Heading>
      <Muted>{t('privacy.intro')}</Muted>
      <Text accessibilityRole="header" style={{ fontWeight: '700', color: th.text }}>{t('privacy.export.title')}</Text>
      <Muted>{t('privacy.export.hint')}</Muted>
      {d.export?.status === 'queued' ? <View accessibilityLiveRegion="polite"><Muted>{t('privacy.export.preparing')}</Muted></View> : null}
      {d.export?.status === 'ready' ? (
        <View style={{ gap: 8 }}>
          <Muted>{t('privacy.export.ready', { date: day(d.export.expires_at) })}</Muted>
          <Button title={t('privacy.export.download')} loading={send.isPending} onPress={() => send.mutate(d.export!.id)} testID="export-download" />
        </View>
      ) : null}
      {!d.export || d.export.status === 'expired' || d.export.status === 'failed' ? <Button title={t('privacy.export.ask')} variant="secondary" loading={ask.isPending} onPress={() => ask.mutate()} testID="export-ask" /> : null}
      <Text accessibilityRole="header" style={{ fontWeight: '700', color: th.text }}>{t('privacy.delete.title')}</Text>
      <Muted>{t('privacy.delete.hint')}</Muted>
      {d.deletion.status === 'pending' ? (
        <View style={{ gap: 8 }}>
          <Banner kind="info">{t('privacy.delete.pending', { date: day(d.deletion.scheduled_for) })}</Banner>
          <Button title={t('privacy.delete.undo')} variant="secondary" loading={undo.isPending} onPress={() => undo.mutate()} testID="delete-undo" />
        </View>
      ) : d.deletion.blockers.length > 0 ? (
        <Banner kind="error">{`${t('privacy.delete.blocked')}\n${d.deletion.blockers.map((b) => `• ${t(`privacy.delete.blockers.${b}`)}`).join('\n')}`}</Banner>
      ) : confirming ? (
        <View style={{ gap: 8 }}>
          <TextField label={t('privacy.delete.typeWord')} value={typed} onChangeText={setTyped} autoCapitalize="characters" autoCorrect={false} testID="delete-word" />
          <Button title={t('privacy.delete.confirm')} variant="danger" disabled={typed !== 'DELETE'} loading={erase.isPending} onPress={() => erase.mutate()} testID="delete-confirm" />
          <Button title={t('common.cancel')} variant="secondary" onPress={() => setConfirming(false)} />
        </View>
      ) : <Button title={t('privacy.delete.start')} variant="danger" onPress={() => setConfirming(true)} testID="delete-start" />}
      {err ? <ErrorBanner error={err} /> : null}
      {needsStepUp ? <StepUp onDone={() => { ask.reset(); erase.reset(); send.reset(); }} /> : null}
    </ScrollView>
  );
}
