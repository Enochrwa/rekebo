import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useAuthState } from '@/auth/auth-provider';
import { digits, Screen, useFleet } from '@/features/fleet/common';
import { call } from '@/lib/call';
import { Button, Card, ErrorBanner, Muted, TextField } from '@/ui';
import { ReportCard, rwf } from './common';

/** Records a fee share the inspector has sent; the API refuses more than is owed. */
function Payment({ inspectorId }: { inspectorId: string }) {
  const { t, auth } = useFleet();
  const qc = useQueryClient();
  const [amount, setAmount] = useState('');
  const [reference, setReference] = useState('');
  const save = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/admin/cheki/inspectors/{inspector_id}/remittances', { params: { path: { inspector_id: inspectorId } }, body: { amount: Number(amount), reference } })),
    onSuccess: () => { setAmount(''); setReference(''); void qc.invalidateQueries({ queryKey: ['admin', 'cheki'] }); },
  });
  return (
    <>
      <TextField label={t('cheki.admin.amount')} value={amount} onChangeText={(v) => setAmount(digits(v))} keyboardType="number-pad" testID={`pay-amount-${inspectorId}`} />
      <TextField label={t('cheki.ref')} value={reference} onChangeText={setReference} testID={`pay-ref-${inspectorId}`} />
      {save.error ? <ErrorBanner error={save.error} /> : null}
      <Button title={t('cheki.admin.record')} testID={`pay-${inspectorId}`} disabled={!Number(amount) || reference.trim().length < 4 || save.isPending} onPress={() => save.mutate()} />
    </>
  );
}

/** Moderation on the phone: applications, complaints, audits and the inspectors' fee payments. */
export function AdminChekiScreen() {
  const { t, lang, auth } = useFleet();
  const { user } = useAuthState();
  const qc = useQueryClient();
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin', 'cheki'] }) });
  const numbers = useQuery({ queryKey: ['admin', 'cheki', 'numbers'], retry: false, queryFn: () => call(auth.client.GET('/v1/admin/cheki/numbers')) });
  const people = useQuery({ queryKey: ['admin', 'cheki', 'people', lang], queryFn: () => call(auth.client.GET('/v1/admin/cheki/inspectors', { params: { query: { lang } } })) });
  const complaints = useQuery({ queryKey: ['admin', 'cheki', 'complaints'], queryFn: () => call(auth.client.GET('/v1/admin/cheki/complaints')) });
  const audits = useQuery({ queryKey: ['admin', 'cheki', 'audits', lang], queryFn: () => call(auth.client.GET('/v1/admin/cheki/audits', { params: { query: { lang } } })) });
  const n = numbers.data;
  const error = act.error ?? people.error ?? complaints.error ?? audits.error;
  return (
    <Screen>
      {error ? <ErrorBanner error={error} /> : null}
      {n ? <Muted>{`${t('cheki.admin.certified')}: ${n.certified_inspectors} · ${t('cheki.admin.reports')}: ${n.reports} · ${t('cheki.admin.auditsPassed')}: ${n.audits_passed} · ${t('cheki.admin.auditsFailed')}: ${n.audits_failed}`}</Muted> : null}
      {complaints.data?.map((c) => (
        <Card key={c.id}>
          <Muted>{`${c.title} · ${t(`cheki.reason.${c.reason}`)} · ${c.detail}`}</Muted>
          {([true, false] as const).map((upheld) => <Button key={String(upheld)} variant={upheld ? 'primary' : 'ghost'} title={t(upheld ? 'cheki.admin.uphold' : 'cheki.admin.dismiss')} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/cheki/complaints/{complaint_id}/decide', { params: { path: { complaint_id: c.id } }, body: { upheld, note: '' } })))} />)}
        </Card>
      ))}
      {people.data?.map((r) => {
        const decide = (decision: 'approve' | 'reject' | 'suspend') => act.mutate(() => call(auth.client.POST('/v1/admin/cheki/inspectors/{inspector_id}/decision', { params: { path: { inspector_id: r.id } }, body: { decision, note: '' } })));
        return (
          <Card key={r.id}>
            <Muted>{`${r.display_name} · ${t(`cheki.standing.${r.status}`)} · ${r.district_name ?? ''} · ${r.contact_phone ?? ''}`}</Muted>
            {r.bio ? <Muted>{r.bio}</Muted> : null}
            {r.owed > 0 ? <Muted>{t('cheki.owed', { amount: rwf(r.owed) })}</Muted> : null}
            {r.owed > 0 && user?.roles?.includes('admin') ? <Payment inspectorId={r.id} /> : null}
            <Button title={t('cheki.admin.approve')} testID={`approve-${r.id}`} onPress={() => decide('approve')} />
            {r.status === 'applied' ? <Button variant="ghost" title={t('cheki.admin.reject')} onPress={() => decide('reject')} /> : null}
            {r.status === 'approved' ? <Button variant="ghost" title={t('cheki.admin.suspend')} onPress={() => decide('suspend')} /> : null}
          </Card>
        );
      })}
      {audits.data?.map((a) => (
        <Card key={a.inspection_id}>
          <ReportCard report={a.report} />
          {(['passed', 'failed'] as const).map((verdict) => <Button key={verdict} variant={verdict === 'passed' ? 'primary' : 'ghost'} title={t(`cheki.admin.${verdict}`)} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/cheki/inspections/{inspection_id}/audit', { params: { path: { inspection_id: a.inspection_id } }, body: { verdict, note: '' } })))} />)}
        </Card>
      ))}
    </Screen>
  );
}
