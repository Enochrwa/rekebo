import { useMutation, useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { isValidQrCode, normaliseQrCode } from '@/lib/qr';
import { Banner, Button, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, TierBadge, useTheme } from '@/ui';
import { PremisesForm } from './PremisesForm';

export function AgentShopScreen({ businessId }: { businessId: string }) {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const router = useRouter();
  const [code, setCode] = useState('');
  const [bad, setBad] = useState(false);
  const shop = useQuery({
    queryKey: ['agent-shop', businessId],
    queryFn: () => call(auth.client.GET('/v1/agent/businesses/{business_id}', { params: { path: { business_id: businessId } } })),
  });
  const kit = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/agent/businesses/{business_id}/qr-kit', { params: { path: { business_id: businessId } }, body: { code: normaliseQrCode(code) } })),
  });
  if (shop.isPending) return <Loading />;
  if (shop.isError) return <RetryBlock error={shop.error} onRetry={() => void shop.refetch()} />;
  const s = shop.data;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 18, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <View style={{ gap: 6 }}>
        <Heading>{s.name}</Heading>
        <TierBadge tier={s.verification_tier} />
        <Muted>{s.area.name}</Muted>
      </View>
      <PremisesForm businessId={businessId} onDone={() => void shop.refetch()} />
      <View style={{ gap: 10 }}>
        <Heading>{t('mobile.agent.kitTitle')}</Heading>
        <TextField label={t('mobile.qr.codeLabel')} hint={t('mobile.qr.codeHint')} value={code} autoCapitalize="characters" autoCorrect={false} maxLength={12} onChangeText={(v) => { setCode(v); setBad(false); }} error={bad ? t('mobile.qr.badFormat') : null} testID="kit-code" />
        <Button title={t('mobile.agent.kitAssign')} variant="secondary" loading={kit.isPending} onPress={() => (isValidQrCode(code) ? kit.mutate() : setBad(true))} testID="kit-assign" />
        {kit.isError ? <ErrorBanner error={kit.error} /> : null}
        {kit.isSuccess ? <Banner kind="success">{t('mobile.agent.kitDone')}</Banner> : null}
      </View>
      <Button title={t('mobile.agent.addListing')} onPress={() => push(router, `/agent/${businessId}/template`)} testID="agent-add-listing" />
    </ScrollView>
  );
}
