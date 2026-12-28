import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Alert, Text, View } from 'react-native';
import { call } from '@/lib/call';
import { replace } from '@/lib/nav';
import { Banner, Button, Card, ErrorBanner, Heading, Muted, TextField } from '@/ui';
import { canWrite, Choice, useDepartments, useFleet, type Organisation } from './common';
import { OrganisationForm, type OrgBody } from './Home';

const ROLES = ['admin', 'manager', 'viewer'] as const;

export function People({ org }: { org: Organisation }) {
  const { t, lang, auth, th } = useFleet();
  const qc = useQueryClient();
  const router = useRouter();
  const admin = org.my_role === 'admin';
  const path = { organization_id: org.id };
  const members = useQuery({ queryKey: ['fleet', org.id, 'members'], queryFn: () => call(auth.client.GET('/v1/organizations/{organization_id}/members', { params: { path } })) });
  const invites = useQuery({ queryKey: ['fleet', org.id, 'invitations'], enabled: admin, queryFn: () => call(auth.client.GET('/v1/organizations/{organization_id}/invitations', { params: { path } })) });
  const departments = useDepartments(org.id);
  const [phone, setPhone] = useState('');
  const [role, setRole] = useState<(typeof ROLES)[number]>('viewer');
  const [name, setName] = useState('');
  const [settings, setSettings] = useState(false);
  const refresh = () => void qc.invalidateQueries({ queryKey: ['fleet'] });
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: refresh });
  const invite = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/organizations/{organization_id}/invitations', { params: { path }, body: { phone, role } })),
    onSuccess: () => { setPhone(''); refresh(); },
  });
  const roles = ROLES.map((r) => ({ value: r, label: t(`fleet.roles.${r}`) }));
  return (
    <View style={{ gap: 12 }}>
      {members.error ? <ErrorBanner error={members.error} /> : null}
      {act.error ? <ErrorBanner error={act.error} /> : null}
      <Heading>{t('fleet.people.members')}</Heading>
      {members.data?.map((m) => (
        <Card key={m.user_id}>
          <Text style={{ color: th.text, fontWeight: '700' }}>{`${m.display_name ?? m.phone_masked}${m.is_me ? ` ${t('fleet.people.you')}` : ''}`}</Text>
          {admin ? (
            <Choice label={t('fleet.role')} value={m.role} options={roles} onChange={(next) => act.mutate(() => call(auth.client.PATCH('/v1/organizations/{organization_id}/members/{user_id}', { params: { path: { ...path, user_id: m.user_id } }, body: { role: next } })))} />
          ) : <Muted>{t(`fleet.roles.${m.role}`)}</Muted>}
          {m.is_me || admin ? (
            <Button
              title={t(m.is_me ? 'fleet.people.leave' : 'fleet.people.remove')}
              variant="ghost"
              onPress={() => act.mutate(async () => {
                await call(auth.client.DELETE('/v1/organizations/{organization_id}/members/{user_id}', { params: { path: { ...path, user_id: m.user_id } } }));
                if (m.is_me) replace(router, '/fleet');
              })}
            />
          ) : null}
        </Card>
      ))}
      {admin && org.status === 'active' ? (
        <>
          <Heading>{t('fleet.people.invite')}</Heading>
          <TextField label={t('fleet.people.invitePhone')} value={phone} onChangeText={setPhone} keyboardType="phone-pad" maxLength={20} testID="invite-phone" />
          <Choice label={t('fleet.role')} value={role} options={roles} onChange={setRole} />
          {invite.error ? <ErrorBanner error={invite.error} /> : null}
          {invite.isSuccess ? <Banner kind="success">{t('fleet.people.invited')}</Banner> : null}
          <Button title={t('fleet.people.send')} testID="invite-send" loading={invite.isPending} disabled={phone.trim().length < 6} onPress={() => invite.mutate()} />
          {invites.data?.length ? <Muted>{t('fleet.people.pending')}</Muted> : null}
          {invites.data?.map((i) => (
            <Card key={i.id}>
              <Muted>{`${i.phone_masked} · ${t(`fleet.roles.${i.role}`)}`}</Muted>
              <Button title={t('fleet.people.revoke')} variant="ghost" onPress={() => act.mutate(() => call(auth.client.DELETE('/v1/organizations/{organization_id}/invitations/{invitation_id}', { params: { path: { ...path, invitation_id: i.id } } })))} />
            </Card>
          ))}
        </>
      ) : null}
      <Heading>{t('fleet.people.departments')}</Heading>
      {departments.data?.map((d) => (
        <Card key={d.id}>
          <Text style={{ color: th.text }}>{d.name}</Text>
          {canWrite(org) ? <Button title={t('fleet.people.deleteDepartment')} variant="ghost" onPress={() => act.mutate(() => call(auth.client.DELETE('/v1/organizations/{organization_id}/departments/{department_id}', { params: { path: { ...path, department_id: d.id } } })))} /> : null}
        </Card>
      ))}
      {canWrite(org) ? (
        <>
          <TextField label={t('fleet.people.newDepartment')} value={name} onChangeText={setName} maxLength={60} testID="department-name" />
          <Button title={t('fleet.people.addDepartment')} variant="secondary" disabled={!name.trim()} onPress={() => act.mutate(async () => { await call(auth.client.POST('/v1/organizations/{organization_id}/departments', { params: { path }, body: { name } })); setName(''); })} />
        </>
      ) : null}
      {admin && org.status === 'active' ? (
        <>
          <Button title={t('fleet.people.settings')} variant="ghost" onPress={() => setSettings((v) => !v)} />
          {settings ? (
            <>
              <Muted>{t('fleet.people.renameHint')}</Muted>
              <OrganisationForm initial={org} pending={act.isPending} submit={t('fleet.save')} onSubmit={(body: OrgBody) => act.mutate(() => call(auth.client.PATCH('/v1/organizations/{organization_id}', { params: { path, query: { lang } }, body })))} />
              <Button
                title={t('fleet.people.close')}
                variant="danger"
                onPress={() => Alert.alert(t('fleet.people.close'), t('fleet.people.closeConfirm'), [
                  { text: t('common.cancel'), style: 'cancel' },
                  { text: t('fleet.people.close'), style: 'destructive', onPress: () => act.mutate(() => call(auth.client.POST('/v1/organizations/{organization_id}/close', { params: { path } }))) },
                ])}
              />
            </>
          ) : null}
        </>
      ) : null}
    </View>
  );
}
