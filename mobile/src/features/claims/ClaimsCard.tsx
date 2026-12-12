import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { daysLeft, decideClaim, openClaims, type ClaimDecision } from '@/lib/claims';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Button, Card, ErrorBanner, Heading, useTheme } from '@/ui';

export function useClaims() {
  const auth = useAuthManager();
  return useQuery({ queryKey: ['my-claims'], queryFn: () => call(auth.client.GET('/v1/me/claims')) });
}

/** Shops an agent onboarded for this person's phone number. Renders nothing when there are none. */
export function ClaimsCard({ now = new Date() }: { now?: Date }) {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const claims = useClaims();
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: ClaimDecision }) => decideClaim(auth, id, decision),
    onSuccess: async (businessId, v) => {
      await Promise.all([qc.invalidateQueries({ queryKey: ['my-claims'] }), qc.invalidateQueries({ queryKey: ['my-shops'] })]);
      if (v.decision === 'accept' && businessId) push(router, `/biz/${businessId}`);
    },
  });
  const open = openClaims(claims.data ?? [], now);
  if (open.length === 0) return null;
  return (
    <View style={{ gap: 12 }} testID="claims-card">
      <Heading>{t('mobile.claims.title')}</Heading>
      <Text style={{ color: th.textMuted }}>{t('mobile.claims.intro')}</Text>
      {decide.isError ? <ErrorBanner error={decide.error} /> : null}
      {open.map((c) => (
        <Card key={c.id} testID={`claim-${c.id}`}>
          <Text style={{ color: th.text, fontWeight: '700', fontSize: 16 }}>{c.business_name}</Text>
          <Text style={{ color: th.textMuted }}>{t('mobile.claims.daysLeft', { days: daysLeft(c, now) })}</Text>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <View style={{ flex: 1 }}>
              <Button title={t('mobile.claims.accept')} loading={decide.isPending && decide.variables?.id === c.id} onPress={() => decide.mutate({ id: c.id, decision: 'accept' })} testID={`accept-${c.id}`} />
            </View>
            <View style={{ flex: 1 }}>
              <Button title={t('mobile.claims.decline')} variant="secondary" disabled={decide.isPending} onPress={() => decide.mutate({ id: c.id, decision: 'decline' })} testID={`decline-${c.id}`} />
            </View>
          </View>
        </Card>
      ))}
    </View>
  );
}
