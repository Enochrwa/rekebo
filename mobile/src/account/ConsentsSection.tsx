import { Text, View } from 'react-native';
import { messageFor, unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuthManager, useAuthState } from '@/auth/auth-provider';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, SwitchRow, useTheme } from '@/ui';

export function ConsentsSection() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const { user } = useAuthState();
  const qc = useQueryClient();
  const key = ['me', 'consents'];
  const consents = useQuery({ queryKey: key, queryFn: async () => unwrap(await auth.client.GET('/v1/me/consents')) });
  const save = useMutation({
    mutationFn: async (items: { purpose: string; version: number; granted: boolean }[]) =>
      unwrap(await auth.client.PUT('/v1/me/consents', { body: { items } })),
    onSuccess: async (data) => {
      qc.setQueryData(key, data);
      auth.setUser(unwrap(await auth.client.GET('/v1/me')));
    },
  });
  const pending = user?.pending_consents ?? [];

  return (
    <View style={{ gap: 12 }}>
      <Text accessibilityRole="header" style={{ fontSize: 18, fontWeight: '600', color: th.text }}>{t('account.privacy.title')}</Text>
      <Text style={{ color: th.textMuted }}>{t('account.privacy.intro')}</Text>
      {pending.length > 0 ? (
        <View style={{ gap: 8, borderWidth: 1, borderColor: th.primary, borderRadius: 10, padding: 12 }}>
          <Text style={{ color: th.text, fontWeight: '600' }}>{t('consent.reprompt.title')}</Text>
          <Text style={{ color: th.text }}>{t('consent.reprompt.body')}</Text>
          <Button title={t('consent.reprompt.accept')} loading={save.isPending} onPress={() => save.mutate(pending.map((p) => ({ ...p, granted: true })))} />
        </View>
      ) : null}
      {save.isError ? <Banner kind="error">{t(messageFor(save.error).key)}</Banner> : null}
      {(consents.data ?? []).map((c) => (
        <SwitchRow
          key={c.purpose}
          label={`${t(`consent.purposes.${c.purpose}.title`)}${c.required ? ` (${t('consent.required')})` : ''}`}
          description={t(`consent.purposes.${c.purpose}.description`)}
          value={c.granted && c.up_to_date}
          disabled={c.required || save.isPending}
          onValueChange={(v) => save.mutate([{ purpose: c.purpose, version: c.current_version, granted: v }])}
        />
      ))}
    </View>
  );
}
