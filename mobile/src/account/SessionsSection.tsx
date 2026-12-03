import { Text, View } from 'react-native';
import { relativeTime } from '@rekebo/i18n';
import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuthManager } from '@/auth/auth-provider';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, useTheme } from '@/ui';

export function SessionsSection() {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const key = ['me', 'sessions'];
  const sessions = useQuery({ queryKey: key, queryFn: async () => unwrap(await auth.client.GET('/v1/me/sessions')) });
  const refetch = () => qc.invalidateQueries({ queryKey: key });
  const revoke = useMutation({
    mutationFn: async (id: string) => {
      const r = await auth.client.DELETE('/v1/me/sessions/{session_id}', { params: { path: { session_id: id } } });
      if (!r.response.ok && r.response.status !== 404) unwrap(r);
    },
    onSuccess: refetch,
  });
  const revokeOthers = useMutation({
    mutationFn: async () => unwrap(await auth.client.DELETE('/v1/me/sessions')),
    onSuccess: refetch,
  });
  const rows = sessions.data ?? [];
  const now = new Date();

  return (
    <View style={{ gap: 12 }}>
      <Text accessibilityRole="header" style={{ fontSize: 18, fontWeight: '600', color: th.text }}>{t('account.sessions.title')}</Text>
      <Text style={{ color: th.textMuted }}>{t('account.sessions.intro')}</Text>
      {sessions.isError ? <Banner kind="error">{t('errors.generic')}</Banner> : null}
      {rows.map((s) => (
        <View key={s.id} style={{ borderWidth: 1, borderColor: th.border, borderRadius: 10, padding: 12, gap: 8 }}>
          <Text style={{ color: th.text, fontWeight: '600' }}>
            {s.device_label ?? t('account.sessions.unknownDevice')}{s.current ? `  ·  ${t('account.sessions.current')}` : ''}
          </Text>
          <Text style={{ color: th.textMuted }}>{t('account.sessions.lastActive', { when: relativeTime(s.last_seen_at, now, locale) })}</Text>
          {!s.current ? <Button variant="secondary" title={t('account.sessions.signOut')} loading={revoke.isPending && revoke.variables === s.id} onPress={() => revoke.mutate(s.id)} /> : null}
        </View>
      ))}
      {rows.some((s) => !s.current) ? (
        <Button variant="danger" title={t('account.sessions.signOutOthers')} loading={revokeOthers.isPending} onPress={() => revokeOthers.mutate()} />
      ) : sessions.isSuccess ? (
        <Text style={{ color: th.textMuted }}>{t('account.sessions.empty')}</Text>
      ) : null}
    </View>
  );
}
