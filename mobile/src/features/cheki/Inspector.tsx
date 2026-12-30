import type { components } from '@rekebo/api-client';
import { outcome, type ChekiAnswer } from '@rekebo/validators';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Linking, Text } from 'react-native';
import { Choice, day, digits, Screen, useDeviceKinds, useDistricts, useFleet, useIntentKey } from '@/features/fleet/common';
import { PhotoStrip, type Photo } from '@/features/shop/PhotoStrip';
import { call } from '@/lib/call';
import { uploadInspectionPhoto } from '@/lib/media';
import { push } from '@/lib/nav';
import { Banner, Button, Card, ErrorBanner, Loading, Muted, RetryBlock, SwitchRow, TextField } from '@/ui';
import { ReportCard, rwf, type Inspection } from './common';

type Inspector = components['schemas']['InspectorOut'];

function ProfileForm({ initial }: { initial: Inspector | null }) {
  const { t, lang, auth } = useFleet();
  const qc = useQueryClient();
  const districts = useDistricts();
  const kinds = useDeviceKinds();
  const info = useQuery({ queryKey: ['cheki', 'info'], queryFn: () => call(auth.client.GET('/v1/public/cheki/info')) });
  const [name, setName] = useState(initial?.display_name ?? '');
  const [phone, setPhone] = useState(initial?.contact_phone ?? '');
  const [bio, setBio] = useState(initial?.bio ?? '');
  const [years, setYears] = useState(String(initial?.experience_years ?? 0));
  const [district, setDistrict] = useState(initial?.district_id ?? '');
  const [chosen, setChosen] = useState<string[]>(initial?.category_ids ?? []);
  const [accepting, setAccepting] = useState(initial?.accepting ?? true);
  const [agreed, setAgreed] = useState(false);
  const save = useMutation({
    mutationFn: () => call(auth.client.PUT('/v1/me/cheki/inspector', { params: { query: { lang } }, body: { display_name: name, contact_phone: phone, bio, experience_years: Number(years), district_id: district, category_ids: chosen, accepting, conduct_version: info.data?.conduct_version ?? 0 } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['cheki'] }),
  });
  return (
    <Card>
      <TextField label={t('cheki.apply.name')} value={name} onChangeText={setName} testID="cheki-name" />
      <TextField label={t('cheki.phone')} value={phone} onChangeText={setPhone} keyboardType="phone-pad" />
      <TextField label={t('cheki.apply.bio')} value={bio} onChangeText={setBio} multiline />
      <TextField label={t('cheki.apply.years')} value={years} onChangeText={(v) => setYears(digits(v))} keyboardType="number-pad" />
      <Choice label={t('cheki.district')} value={district} onChange={setDistrict} options={(districts.data ?? []).map((a) => ({ value: a.id, label: a.name }))} />
      <Muted>{t('cheki.apply.kinds')}</Muted>
      {kinds.map((c) => <SwitchRow key={c.id} label={c.name} value={chosen.includes(c.id)} onValueChange={(on) => setChosen((all) => (on ? [...all, c.id] : all.filter((x) => x !== c.id)))} />)}
      <SwitchRow label={t('cheki.apply.accepting')} value={accepting} onValueChange={setAccepting} />
      <SwitchRow label={t('cheki.apply.conduct')} value={agreed} onValueChange={setAgreed} />
      {initial?.status === 'approved' ? <Muted>{t('cheki.apply.recheck')}</Muted> : null}
      {save.error ? <ErrorBanner error={save.error} /> : null}
      <Button title={t('cheki.apply.send')} testID="cheki-apply" disabled={!agreed || !info.data || !district || name.trim().length < 2 || chosen.length < 1 || chosen.length > 8 || save.isPending} onPress={() => save.mutate()} />
    </Card>
  );
}

export function InspectorDeskScreen() {
  const { t, lang, auth } = useFleet();
  const router = useRouter();
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const me = useQuery({ queryKey: ['cheki', 'me', lang], queryFn: () => call(auth.client.GET('/v1/me/cheki/inspector', { params: { query: { lang } } })) });
  const jobs = useQuery({ queryKey: ['cheki', 'jobs', lang], enabled: !!me.data, queryFn: () => call(auth.client.GET('/v1/me/cheki/jobs', { params: { query: { lang } } })) });
  const take = useMutation({
    mutationFn: (id: string) => call(auth.client.POST('/v1/cheki/inspections/{inspection_id}/accept', { params: { path: { inspection_id: id } } })),
    onSettled: () => void qc.invalidateQueries({ queryKey: ['cheki'] }),
  });
  const p = me.data;
  return (
    <Screen>
      {me.isPending ? <Loading /> : null}
      {me.isError ? <RetryBlock error={me.error} hasCache={!!me.data} onRetry={() => void me.refetch()} /> : null}
      {take.error ? <ErrorBanner error={take.error} /> : null}
      {p ? (
        <Card>
          <Muted>{`${t(`cheki.standing.${p.status}`)} ${p.status_note}`}</Muted>
          {p.certified_until ? <Muted>{t('cheki.certifiedUntil', { date: day(p.certified_until) })}</Muted> : null}
          <Muted>{t('cheki.record', { reports: p.record.reports, passed: p.record.audits_passed, failed: p.record.audits_failed })}</Muted>
          {p.owed > 0 ? <Banner kind="info">{t('cheki.owed', { amount: rwf(p.owed) })}</Banner> : null}
        </Card>
      ) : null}
      {p?.certified && jobs.data?.open.length === 0 ? <Muted>{t('cheki.noOpen')}</Muted> : null}
      {jobs.data?.open.map((j) => (
        <Card key={j.id}>
          <Muted>{`${j.title} · ${j.category_name} · ${t('cheki.yourShare', { fee: rwf(j.fee), share: rwf(j.platform_fee ?? 0) })}`}</Muted>
          <Button title={t('cheki.accept')} testID={`take-${j.id}`} disabled={take.isPending} onPress={() => take.mutate(j.id)} />
        </Card>
      ))}
      {jobs.data?.mine.map((j) => <Button key={j.id} variant="secondary" title={`${j.title} · ${t(`cheki.status.${j.status}`)}`} onPress={() => push(router, `/cheki/${j.id}`)} />)}
      {p ? <Button variant="ghost" title={t('cheki.apply.title')} onPress={() => setEditing(!editing)} /> : null}
      {me.isSuccess && (editing || !p) ? <ProfileForm initial={p ?? null} /> : null}
    </Screen>
  );
}

const ANSWERS = ['pass', 'fail', 'na'] as const;

export function InspectorView({ job }: { job: Inspection }) {
  const { t, lang, auth, th } = useFleet();
  const qc = useQueryClient();
  const keyFor = useIntentKey();
  const path = { inspection_id: job.id };
  const [answers, setAnswers] = useState<Record<string, ChekiAnswer>>({});
  const [match, setMatch] = useState(false);
  const [summary, setSummary] = useState('');
  const [method, setMethod] = useState<'momo' | 'cash'>('momo');
  const [ref, setRef] = useState('');
  const [photos, setPhotos] = useState<Photo[]>([]);
  const refresh = () => void qc.invalidateQueries({ queryKey: ['cheki'] });
  const release = useMutation({ mutationFn: () => call(auth.client.POST('/v1/cheki/inspections/{inspection_id}/release', { params: { path } })), onSuccess: refresh });
  const submit = useMutation({
    mutationFn: () => {
      const body = { answers, identity_match: match, summary, payment_method: method, payment_ref: method === 'momo' ? ref : '', photo_media_ids: photos.map((p) => p.id) };
      return call(auth.client.POST('/v1/cheki/inspections/{inspection_id}/report', { params: { path, header: { 'Idempotency-Key': keyFor(body) }, query: { lang } }, body }));
    },
    onSuccess: () => { keyFor.done(); refresh(); },
  });
  const complete = job.checklist.every((i) => answers[i.key]);
  const preview = complete ? outcome(job.checklist, answers, match) : null;
  return (
    <>
      <Muted>{t('cheki.yourShare', { fee: rwf(job.fee), share: rwf(job.platform_fee ?? 0) })}</Muted>
      {job.note ? <Muted>{job.note}</Muted> : null}
      {job.contact?.phone ? <Button variant="secondary" title={t('cheki.call', { phone: job.contact.phone })} onPress={() => void Linking.openURL(`tel:${job.contact?.phone}`)} /> : null}
      {job.shop ? <Muted>{`${job.shop.name} ${job.shop.phone ?? ''}`}</Muted> : null}
      {job.identifiers ? <Muted>{t('cheki.last4', { imei: job.identifiers.imei_last4 ?? '—', serial: job.identifiers.serial_last4 ?? '—' })}</Muted> : null}
      {job.report ? <ReportCard report={job.report} /> : null}
      {release.error || submit.error ? <ErrorBanner error={release.error ?? submit.error} /> : null}
      {job.status === 'accepted' ? (
        <>
          {job.checklist.map((i) => (
            <Choice key={i.key} testID={i.key} label={i.critical ? `${i.label} (${t('cheki.critical')})` : i.label} value={answers[i.key] ?? ''} onChange={(v) => setAnswers((a) => ({ ...a, [i.key]: v }))} options={ANSWERS.map((v) => ({ value: v, label: t(`cheki.answer.${v}`) }))} />
          ))}
          <SwitchRow label={t('cheki.identity')} value={match} onValueChange={setMatch} />
          <PhotoStrip photos={photos} onChange={setPhotos} purpose="evidence" upload={(uri, mime) => uploadInspectionPhoto(auth, uri, mime)} max={6} cameraOnly label={t('cheki.photos')} />
          <Muted>{t('cheki.photosHint')}</Muted>
          <TextField label={t('cheki.summary')} value={summary} onChangeText={setSummary} multiline />
          <Choice label={t('cheki.paidBy')} testID="paid" value={method} onChange={setMethod} options={(['momo', 'cash'] as const).map((v) => ({ value: v, label: t(`cheki.${v}`) }))} />
          {method === 'momo' ? <TextField label={t('cheki.ref')} value={ref} onChangeText={setRef} testID="cheki-ref" /> : null}
          {preview ? <Banner kind="info">{`${t(`cheki.result.${preview.result}`)} · ${t('cheki.grade', { grade: preview.grade.toUpperCase() })}`}</Banner> : null}
          <Text style={{ color: th.text }}>{t('cheki.final')}</Text>
          <Button title={t('cheki.submit')} testID="cheki-submit" disabled={!complete || (method === 'momo' && !ref.trim()) || submit.isPending} onPress={() => submit.mutate()} />
          <Button variant="ghost" title={t('cheki.release')} onPress={() => release.mutate()} />
        </>
      ) : null}
    </>
  );
}
