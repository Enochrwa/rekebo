import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';

type Endorsement = components['schemas']['TeamEndorsementOut'];

export const normaliseCode = (raw: string): string => raw.trim().replace(/[\s-]+/g, '').toUpperCase();
export const validCode = (raw: string): boolean => {
  const n = normaliseCode(raw).length;
  return n >= 8 && n <= 24;
};

/** A shop vouches for people on its team (S8-02). Owners and managers; each withdraws its own. */
export function TeamScreen({ businessId }: { businessId: string }) {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [code, setCode] = useState('');
  const [done, setDone] = useState(false);
  const key = ['biz', businessId, 'technicians'];
  const path = { business_id: businessId };
  const list = useQuery({ queryKey: key, queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/technicians', { params: { path } })) });
  const add = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/technicians', { params: { path }, body: { code: normaliseCode(code) } })),
    onSuccess: () => { setCode(''); setDone(true); void qc.invalidateQueries({ queryKey: key }); },
  });
  const withdraw = useMutation({
    mutationFn: (id: string) => call(auth.client.DELETE('/v1/businesses/{business_id}/technicians/{endorsement_id}', { params: { path: { ...path, endorsement_id: id } } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: key }),
  });
  const rows: Endorsement[] = list.data ?? [];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('shop.endorse.title')}</Heading>
      <Muted>{t('shop.endorse.intro')}</Muted>
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && rows.length === 0 ? <EmptyState title={t('shop.endorse.empty')} /> : null}
      {rows.map((e) => (
        <Card key={e.id} testID={`endorsement-${e.id}`}>
          <View style={{ gap: 4 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{e.technician_name}</Text>
            <Muted>{e.technician_code}</Muted>
            <Button title={t('shop.endorse.withdraw')} variant="secondary" loading={withdraw.isPending && withdraw.variables === e.id} onPress={() => withdraw.mutate(e.id)} testID={`withdraw-${e.id}`} />
          </View>
        </Card>
      ))}
      <TextField label={t('shop.endorse.code')} value={code} autoCapitalize="characters" autoCorrect={false} autoComplete="off" onChangeText={(v) => { setDone(false); setCode(v); }} testID="endorse-code" />
      {done ? <Banner kind="success">{t('shop.endorse.done')}</Banner> : null}
      {add.isError ? <ErrorBanner error={add.error} /> : null}
      {withdraw.isError ? <ErrorBanner error={withdraw.error} /> : null}
      <Button title={t('shop.endorse.add')} loading={add.isPending} disabled={!validCode(code)} onPress={() => add.mutate()} testID="endorse-add" />
    </ScrollView>
  );
}
