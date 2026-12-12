import { useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { getPosition } from '@/lib/device';
import { useI18n } from '@/lib/i18n';
import { CHECKLIST_KEYS, emptyPremises, MIN_PHOTOS, premisesBody, validatePremises, type PremisesForm as Form, type PremisesProblem, type PremisesResult } from '@/lib/premises';
import { Banner, Button, Chip, ErrorBanner, Muted, SwitchRow, TextField, useTheme } from '@/ui';
import { PhotoStrip, type Photo } from '../shop/PhotoStrip';

const RESULTS: PremisesResult[] = ['pass', 'fail', 'follow_up'];

export function PremisesForm({ businessId, onDone }: { businessId: string; onDone?: () => void }) {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const [form, setForm] = useState<Form>(emptyPremises);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [problems, setProblems] = useState<PremisesProblem[]>([]);
  const [gps, setGps] = useState<'idle' | 'busy' | 'denied' | 'unavailable'>('idle');
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  const [outcome, setOutcome] = useState<{ verified: boolean; distance: number | null } | null>(null);

  const patch = (p: Partial<Form>) => setForm((f) => ({ ...f, ...p }));
  const withPhotos = (): Form => ({ ...form, photoIds: photos.map((p) => p.id) });

  async function capture() {
    setGps('busy');
    const r = await getPosition();
    if (r.ok) { patch({ position: r.coords }); setGps('idle'); } else setGps(r.reason);
  }

  async function submit() {
    const f = withPhotos();
    const found = validatePremises(f);
    setProblems(found);
    if (found.length) return;
    setSaving(true);
    setFailure(null);
    try {
      const out = await call(auth.client.POST('/v1/agent/businesses/{business_id}/verify-premises', { params: { path: { business_id: businessId } }, body: premisesBody(f) }));
      setOutcome({ verified: out.verified, distance: out.distance_m });
      onDone?.();
    } catch (e) {
      setFailure(e);
    } finally {
      setSaving(false);
    }
  }

  if (outcome) {
    return <Banner kind="success">{outcome.verified ? t('mobile.premises.verified') : t('mobile.premises.recorded')}</Banner>;
  }
  const has = (p: PremisesProblem) => problems.includes(p);
  return (
    <View style={{ gap: 12 }}>
      <Text style={{ color: th.text, fontWeight: '700', fontSize: 16 }}>{t('mobile.premises.title')}</Text>
      {CHECKLIST_KEYS.map((k) => (
        <SwitchRow key={k} label={t(`mobile.premises.check.${k}`)} value={form.checklist[k]} onValueChange={(v) => patch({ checklist: { ...form.checklist, [k]: v } })} />
      ))}
      {has('checklist') ? <Banner kind="error">{t('mobile.premises.failures.checklistFailed')}</Banner> : null}
      <SwitchRow label={t('mobile.premises.consent')} description={t('mobile.premises.consentHelp')} value={form.consent} onValueChange={(v) => patch({ consent: v })} />
      {has('consent') ? <Banner kind="error">{t('mobile.premises.failures.consentMissing')}</Banner> : null}
      <PhotoStrip photos={photos} onChange={setPhotos} purpose="evidence" max={12} cameraOnly label={t('mobile.premises.photos', { min: MIN_PHOTOS })} />
      {has('photos') ? <Banner kind="error">{t('mobile.premises.failures.photosMissing')}</Banner> : null}
      <Button title={form.position ? t('mobile.premises.gpsDone') : t('mobile.premises.gps')} variant="secondary" loading={gps === 'busy'} onPress={() => void capture()} testID="prem-gps" />
      {form.position ? <Muted>{form.position.lat.toFixed(5)}, {form.position.lng.toFixed(5)}</Muted> : null}
      {gps === 'denied' ? <Banner>{t('mobile.find.locationDenied')}</Banner> : null}
      {has('position') ? <Banner kind="error">{t('mobile.premises.failures.gpsNeeded')}</Banner> : null}
      <Text style={{ color: th.text, fontWeight: '600' }}>{t('mobile.premises.result')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {RESULTS.map((r) => <Chip key={r} label={t(`mobile.premises.results.${r}`)} selected={form.result === r} onPress={() => patch({ result: r })} testID={`result-${r}`} />)}
      </View>
      <TextField label={t('mobile.premises.notes')} value={form.notes} onChangeText={(v) => patch({ notes: v })} multiline maxLength={500} />
      {failure ? <ErrorBanner error={failure} /> : null}
      <Button title={t('mobile.premises.submit')} loading={saving} onPress={() => void submit()} testID="prem-submit" />
    </View>
  );
}
