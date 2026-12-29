import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Linking, Text } from 'react-native';
import { Choice, Screen, useDistricts, useFleet, useIntentKey } from '@/features/fleet/common';
import { call } from '@/lib/call';
import { push, replace } from '@/lib/nav';
import { Banner, Button, Card, ErrorBanner, Loading, Muted, RetryBlock, SwitchRow, TextField } from '@/ui';
import { ReportCard, rwf, type Inspection } from './common';

export function MyInspectionsScreen() {
  const { t, lang, auth } = useFleet();
  const router = useRouter();
  const mine = useQuery({ queryKey: ['cheki', 'mine', lang], queryFn: () => call(auth.client.GET('/v1/me/cheki/inspections', { params: { query: { lang } } })) });
  return (
    <Screen>
      <Muted>{t('cheki.intro')}</Muted>
      {mine.isPending ? <Loading /> : null}
      {mine.isError ? <RetryBlock error={mine.error} hasCache={!!mine.data} onRetry={() => void mine.refetch()} /> : null}
      {mine.data?.length === 0 ? <Muted>{`${t('cheki.none')} ${t('cheki.fromHint')}`}</Muted> : null}
      {mine.data?.map((i) => <Button key={i.id} variant="secondary" title={`${i.title} · ${t(`cheki.status.${i.status}`)}`} onPress={() => push(router, `/cheki/${i.id}`)} />)}
      <Button variant="ghost" title={t('cheki.becomeInspector')} testID="cheki-inspector" onPress={() => push(router, '/cheki/inspector')} />
    </Screen>
  );
}

export function BookScreen({ listingId, deviceId }: { listingId?: string; deviceId?: string }) {
  const { t, lang, auth } = useFleet();
  const router = useRouter();
  const keyFor = useIntentKey();
  const districts = useDistricts();
  const info = useQuery({ queryKey: ['cheki', 'info'], queryFn: () => call(auth.client.GET('/v1/public/cheki/info')) });
  const [district, setDistrict] = useState('');
  const [phone, setPhone] = useState('');
  const [note, setNote] = useState('');
  const [share, setShare] = useState(false);
  const book = useMutation({
    mutationFn: () => {
      const body = { ...(listingId ? { listing_id: listingId } : { device_id: deviceId }), district_id: district, contact_phone: phone, note, share_contact: share };
      return call(auth.client.POST('/v1/cheki/inspections', { params: { header: { 'Idempotency-Key': keyFor(body) }, query: { lang } }, body }));
    },
    onSuccess: (made) => { keyFor.done(); replace(router, `/cheki/${made.id}`); },
  });
  return (
    <Screen>
      <Muted>{t('cheki.intro')}</Muted>
      {info.data ? <Banner kind="info">{info.data.enabled ? t('cheki.fee', { amount: rwf(info.data.fee) }) : t('cheki.disabled')}</Banner> : null}
      <Choice label={t('cheki.district')} testID="cheki-district" value={district} onChange={setDistrict} options={(districts.data ?? []).map((a) => ({ value: a.id, label: a.name }))} />
      <TextField label={t('cheki.phone')} value={phone} onChangeText={setPhone} keyboardType="phone-pad" testID="cheki-phone" />
      <TextField label={t('cheki.note')} value={note} onChangeText={setNote} />
      <SwitchRow label={t('cheki.consent')} value={share} onValueChange={setShare} />
      {book.error ? <ErrorBanner error={book.error} /> : null}
      <Button title={t('cheki.send')} testID="cheki-send" disabled={!share || !district || phone.length < 6 || book.isPending || info.data?.enabled === false} onPress={() => book.mutate()} />
    </Screen>
  );
}

const REASONS = ['wrong_result', 'no_show', 'conduct', 'payment'] as const;

export function CustomerView({ job }: { job: Inspection }) {
  const { t, auth } = useFleet();
  const router = useRouter();
  const qc = useQueryClient();
  const path = { inspection_id: job.id };
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<(typeof REASONS)[number]>('wrong_result');
  const [detail, setDetail] = useState('');
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: () => void qc.invalidateQueries({ queryKey: ['cheki'] }) });
  return (
    <>
      <Muted>{t('cheki.fee', { amount: rwf(job.fee) })}</Muted>
      {job.inspector ? <Muted>{t('cheki.inspector', { name: job.inspector.display_name })}</Muted> : null}
      {job.contact?.phone ? <Button variant="secondary" title={t('cheki.call', { phone: job.contact.phone })} onPress={() => void Linking.openURL(`tel:${job.contact?.phone}`)} /> : null}
      {job.report ? (
        <>
          <ReportCard report={job.report} />
          <Button variant="ghost" title={t('cheki.openReport')} onPress={() => push(router, `/cheki/r/${job.report?.code}`)} />
        </>
      ) : null}
      {job.complaint ? <Banner kind="info">{`${t(`cheki.complaint.${job.complaint.status}`)} ${job.complaint.decision_note}`}</Banner> : null}
      {act.error ? <ErrorBanner error={act.error} /> : null}
      {job.status === 'requested' || job.status === 'accepted' ? <Button variant="ghost" title={t('cheki.cancel')} testID="cheki-cancel" onPress={() => act.mutate(() => call(auth.client.POST('/v1/cheki/inspections/{inspection_id}/cancel', { params: { path } })))} /> : null}
      {job.can_complain ? (
        <Card>
          <Button variant="ghost" title={t('cheki.complain')} onPress={() => setOpen(!open)} />
          {open ? (
            <>
              <Choice label={t('cheki.complain')} value={reason} onChange={setReason} options={REASONS.map((r) => ({ value: r, label: t(`cheki.reason.${r}`) }))} />
              <TextField label={t('cheki.detail')} value={detail} onChangeText={setDetail} />
              <Button variant="secondary" title={t('cheki.complain')} testID="cheki-complain" onPress={() => act.mutate(() => call(auth.client.POST('/v1/cheki/inspections/{inspection_id}/complaint', { params: { path }, body: { reason, detail } })))} />
            </>
          ) : null}
        </Card>
      ) : null}
    </>
  );
}

/** On a listing: the report that still describes it, and the way to ask for one. */
export function ListingCheki({ listingId }: { listingId: string }) {
  const { t, lang, auth } = useFleet();
  const router = useRouter();
  const report = useQuery({ queryKey: ['cheki', 'listing', listingId, lang], retry: false, queryFn: () => call(auth.client.GET('/v1/public/listings/{listing_id}/cheki', { params: { path: { listing_id: listingId }, query: { lang } } })) });
  return (
    <>
      {report.data?.code ? <ReportCard report={report.data} /> : null}
      <Button variant="secondary" title={t('cheki.book')} testID="cheki-book" onPress={() => push(router, `/cheki/new?listing=${listingId}`)} />
    </>
  );
}

export function PublicReportScreen({ code }: { code: string }) {
  const { lang, auth } = useFleet();
  const q = useQuery({ queryKey: ['cheki', 'report', code, lang], queryFn: () => call(auth.client.GET('/v1/public/cheki/reports/{code}', { params: { path: { code }, query: { lang } } })) });
  return (
    <Screen>
      {q.isPending ? <Loading /> : null}
      {q.isError ? <RetryBlock error={q.error} hasCache={!!q.data} onRetry={() => void q.refetch()} /> : null}
      {q.data ? <ReportCard report={q.data} /> : <Text />}
    </Screen>
  );
}
