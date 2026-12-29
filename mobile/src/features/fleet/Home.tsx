import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { call } from '@/lib/call';
import { push } from '@/lib/nav';
import { Button, Card, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField } from '@/ui';
import { Choice, Screen, useDistricts, useFleet, useIntentKey, type Organisation } from './common';

const KINDS = ['school', 'clinic', 'ngo', 'office'] as const;
export type OrgBody = { name: string; kind: (typeof KINDS)[number]; district_id: string; contact_phone: string };

export function OrganisationForm({ initial, onSubmit, pending, submit }: { initial?: Organisation; onSubmit: (body: OrgBody) => void; pending: boolean; submit: string }) {
  const { t } = useFleet();
  const districts = useDistricts();
  const [body, setBody] = useState<OrgBody>({ name: initial?.name ?? '', kind: initial?.kind ?? 'school', district_id: initial?.district_id ?? '', contact_phone: initial?.contact_phone ?? '' });
  const set = (part: Partial<OrgBody>) => setBody((b) => ({ ...b, ...part }));
  return (
    <View style={{ gap: 12 }}>
      <TextField label={t('fleet.name')} value={body.name} onChangeText={(name) => set({ name })} maxLength={120} testID="org-name" />
      <Choice label={t('fleet.kind')} value={body.kind} onChange={(kind) => set({ kind })} options={KINDS.map((k) => ({ value: k, label: t(`fleet.kinds.${k}`) }))} />
      <Choice label={t('fleet.district')} testID="org-district" value={body.district_id} onChange={(district_id) => set({ district_id })} options={(districts.data ?? []).map((a) => ({ value: a.id, label: a.name }))} />
      <TextField label={t('fleet.phone')} hint={t('fleet.phoneHint')} value={body.contact_phone} onChangeText={(contact_phone) => set({ contact_phone })} keyboardType="phone-pad" maxLength={20} testID="org-phone" />
      <Button title={submit} testID="org-save" loading={pending} disabled={body.name.trim().length < 2 || !body.district_id || body.contact_phone.trim().length < 6} onPress={() => onSubmit(body)} />
    </View>
  );
}

export function FleetHomeScreen() {
  const { t, lang, auth, th } = useFleet();
  const router = useRouter();
  const qc = useQueryClient();
  const keyFor = useIntentKey();
  const [creating, setCreating] = useState(false);
  const mine = useQuery({ queryKey: ['fleet', 'mine', lang], queryFn: () => call(auth.client.GET('/v1/me/organizations', { params: { query: { lang } } })) });
  const invites = useQuery({ queryKey: ['fleet', 'invitations'], queryFn: () => call(auth.client.GET('/v1/me/organization-invitations')) });
  const refresh = () => void qc.invalidateQueries({ queryKey: ['fleet'] });
  const answer = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: refresh });
  const create = useMutation({
    mutationFn: (body: OrgBody) => call(auth.client.POST('/v1/organizations', { params: { header: { 'Idempotency-Key': keyFor(body) }, query: { lang } }, body })),
    onSuccess: (made) => { keyFor.done(); refresh(); setCreating(false); push(router, `/fleet/${made.id}`); },
  });
  return (
    <Screen>
      <Muted>{t('fleet.intro')}</Muted>
      {mine.isPending ? <Loading /> : null}
      {mine.isError ? <RetryBlock error={mine.error} hasCache={!!mine.data} onRetry={() => void mine.refetch()} /> : null}
      {answer.error ? <ErrorBanner error={answer.error} /> : null}
      {invites.data?.length ? <Heading>{t('fleet.invitations')}</Heading> : null}
      {invites.data?.map((i) => (
        <Card key={i.id}>
          <Text style={{ color: th.text }}>{t('fleet.invitedAs', { name: i.organisation_name, role: t(`fleet.roles.${i.role}`) })}</Text>
          <Button title={t('fleet.accept')} testID={`accept-${i.id}`} onPress={() => answer.mutate(() => call(auth.client.POST('/v1/me/organization-invitations/{invitation_id}/accept', { params: { path: { invitation_id: i.id } } })))} />
          <Button title={t('fleet.decline')} variant="ghost" onPress={() => answer.mutate(() => call(auth.client.POST('/v1/me/organization-invitations/{invitation_id}/decline', { params: { path: { invitation_id: i.id } } })))} />
        </Card>
      ))}
      {mine.isSuccess && mine.data.length === 0 ? <Muted>{t('fleet.none')}</Muted> : null}
      {mine.data?.map((o) => (
        <Card key={o.id} label={o.name} testID={`org-${o.id}`} onPress={() => push(router, `/fleet/${o.id}`)}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{o.name}</Text>
          <Muted>{`${t(`fleet.kinds.${o.kind}`)} · ${t(`fleet.roles.${o.my_role}`)}`}</Muted>
        </Card>
      ))}
      <Button title={t('fleet.create')} variant="secondary" testID="org-create" onPress={() => setCreating((v) => !v)} />
      {create.error ? <ErrorBanner error={create.error} /> : null}
      {creating ? <OrganisationForm onSubmit={(b) => create.mutate(b)} pending={create.isPending} submit={t('fleet.create')} /> : null}
    </Screen>
  );
}
