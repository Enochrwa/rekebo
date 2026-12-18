import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, Chip, ErrorBanner, Muted, useTheme } from '@/ui';

/** Managers hand a repair to a technician. Anyone else sees nothing. */
export function AssignTechnician({ businessId, ticketId, etag, current }: { businessId: string; ticketId: string; etag: string; current: string | null }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const members = useQuery({ queryKey: ['members', businessId], retry: false, queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/members', { params: { path: { business_id: businessId } } })) });
  const [pick, setPick] = useState<string | null>(current);
  const assign = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/assign', { params: { path: { business_id: businessId, ticket_id: ticketId }, header: { 'If-Match': etag } as never, query: { lang: locale as 'rw' | 'en' | 'fr' } }, body: { technician_user_id: pick } })),
    onSettled: () => void qc.invalidateQueries({ queryKey: ['shop-ticket', ticketId] }),
  });
  const roster = Array.isArray(members.data) ? members.data : [];
  const me = roster.find((m) => m.is_me);
  if (!me || (me.role !== 'owner' && me.role !== 'manager')) return null;
  return (
    <Card testID="assign-technician">
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{t('repairs.assign.title')}</Text>
        <Muted>{t('repairs.assign.help')}</Muted>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          <Chip label={t('repairs.assign.none')} selected={pick === null} onPress={() => setPick(null)} />
          {roster.map((m) => <Chip key={m.user_id} label={(m.display_name ?? m.phone_masked ?? m.user_id.slice(0, 6)) + (m.is_me ? ` (${t('repairs.assign.you')})` : '')} selected={pick === m.user_id} onPress={() => setPick(m.user_id)} testID={`tech-${m.user_id}`} />)}
        </View>
        {assign.error ? <ErrorBanner error={assign.error} /> : null}
        <Button title={t('repairs.assign.save')} variant="secondary" loading={assign.isPending} disabled={pick === current} onPress={() => assign.mutate()} testID="assign-save" />
      </View>
    </Card>
  );
}
