'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { TemplateFlow } from '@/features/catalogue/template-flow';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { fieldProblemRefs, problemRef } from '@/lib/api-errors';
import { getPosition } from '@/lib/geo';
import { CHECKLIST_KEYS, MIN_PHOTOS, emptyChecklist, premisesBody, validatePremises, type PremisesForm, type VisitResult } from './premises';

/** Kit codes are 8 Crockford-base32 characters, printed on the sticker; forgive spaces, dashes, case. */
export const normaliseKitCode = (raw: string) => raw.toUpperCase().replace(/[\s-]/g, '').replace(/[IL]/g, '1').replace(/O/g, '0');
export const validKitCode = (c: string) => /^[0-9A-HJKMNP-TV-Z]{8}$/.test(c);

export function AgentVisit({ businessId }: { businessId: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const path = { business_id: businessId };
  const shop = useQuery({ queryKey: ['agent', 'shop', businessId], queryFn: async () => unwrap(await auth.client.GET('/v1/agent/businesses/{business_id}', { params: { path } })) });

  const [checklist, setChecklist] = useState(emptyChecklist());
  const [consent, setConsent] = useState(false);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [pin, setPin] = useState<{ lat: number; lng: number; accuracy: number } | null>(null);
  const [geo, setGeo] = useState<'idle' | 'busy' | 'fail'>('idle');
  const [result, setResult] = useState<VisitResult>('pass');
  const [notes, setNotes] = useState('');
  const [show, setShow] = useState(false);
  const [kit, setKit] = useState('');
  const [listing, setListing] = useState(false);

  const form: PremisesForm = { checklist, ownerConsented: consent, photoCount: photos.length, pin, result };
  const failures = validatePremises(form);

  const verify = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/agent/businesses/{business_id}/verify-premises', { params: { path }, body: premisesBody(form, photos.map((p) => p.id), notes) })) });
  const assign = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/agent/businesses/{business_id}/qr-kit', { params: { path }, body: { code: normaliseKitCode(kit) } })) });

  async function capture() {
    setGeo('busy');
    const r = await getPosition();
    if (r.ok) { setPin({ lat: r.lat, lng: r.lng, accuracy: r.accuracy }); setGeo('idle'); } else setGeo('fail');
  }

  if (shop.isError) return <Alert kind="error">{t('errors.generic')}</Alert>;
  if (!shop.data) return <p role="status" className="text-gray-600">…</p>;
  const b = shop.data;
  const serverRefs = verify.error ? fieldProblemRefs(verify.error) : [];
  const otherErr = verify.error && serverRefs.length === 0 ? problemRef(verify.error) : null;

  return (
    <div className="space-y-8">
      <header className="space-y-1">
        <Link href="/agent" className="text-sm text-teal-700 underline">{t('agent.back')}</Link>
        <h1 className="text-2xl font-bold">{b.name}</h1>
        <p className="text-sm text-gray-700">{t(`duka.tier.${b.verification_tier}`)}{b.address_hint ? ` · ${b.address_hint}` : ''}</p>
      </header>

      <form noValidate className="space-y-5" onSubmit={(e) => { e.preventDefault(); setShow(true); if (failures.length === 0) verify.mutate(); }}>
        <h2 className="text-xl font-semibold">{t('agent.premises.title')}</h2>
        <fieldset className="space-y-1">
          <legend className="mb-1 text-sm font-medium">{t('agent.premises.checklist')}</legend>
          {CHECKLIST_KEYS.map((k) => <Checkbox key={k} label={t(`agent.checklist.${k}`)} checked={checklist[k]} onChange={(e) => setChecklist({ ...checklist, [k]: e.target.checked })} />)}
        </fieldset>
        <div className="rounded-lg bg-gray-50 p-3"><Checkbox label={t('agent.premises.consent')} description={t('agent.premises.consentHint')} checked={consent} onChange={(e) => setConsent(e.target.checked)} /></div>
        <MultiPhoto auth={auth} purpose="evidence" capture value={photos} onChange={setPhotos} max={8} label={t('agent.premises.photos')} hint={t('agent.premises.photosHint', { min: MIN_PHOTOS })} />
        <div className="space-y-2">
          <Button type="button" variant="secondary" loading={geo === 'busy'} onClick={() => void capture()}>{pin ? t('agent.gps.recapture') : t('agent.gps.capture')}</Button>
          {pin ? <p className="text-sm text-leaf-900">{t('agent.gps.captured', { lat: pin.lat.toFixed(5), lng: pin.lng.toFixed(5) })} · {t('agent.gps.accuracy', { m: Math.round(pin.accuracy) })}</p> : null}
          {geo === 'fail' ? <Alert kind="info">{t('agent.gps.failed')}</Alert> : null}
        </div>
        <fieldset className="grid grid-cols-3 gap-2">
          <legend className="mb-1 text-sm font-medium">{t('agent.premises.result')}</legend>
          {(['pass', 'fail', 'follow_up'] as const).map((r) => <label key={r} className={`flex min-h-12 cursor-pointer items-center justify-center rounded-lg border text-center text-sm font-semibold ${result === r ? 'border-teal-600 bg-teal-50' : 'border-gray-300'}`}><input type="radio" name="result" className="sr-only" checked={result === r} onChange={() => setResult(r)} />{t(`agent.result.${r}`)}</label>)}
        </fieldset>
        <label className="block space-y-1 text-sm font-medium">{t('agent.premises.notes')}
          <textarea value={notes} maxLength={500} rows={2} onChange={(e) => setNotes(e.target.value)} className="w-full rounded-lg border border-gray-300 p-3 text-base font-normal" />
        </label>
        {show && failures.length > 0 ? <Alert kind="error"><ul className="list-disc pl-4">{failures.map((c) => <li key={c}>{t(`problems.${c}`)}</li>)}</ul></Alert> : null}
        {serverRefs.length > 0 ? <Alert kind="error"><ul className="list-disc pl-4">{serverRefs.map((r) => <li key={r.key}>{t(r.key)}</li>)}</ul></Alert> : null}
        {otherErr ? <Alert kind="error">{t(otherErr.key, otherErr.values)}</Alert> : null}
        {verify.isSuccess ? <Alert kind="success">{verify.data.verified ? t('agent.premises.verified') : t('agent.premises.recorded', { result: t(`agent.result.${verify.data.result}`) })}</Alert> : null}
        <Button type="submit" loading={verify.isPending}>{t('agent.premises.submit')}</Button>
      </form>

      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (validKitCode(normaliseKitCode(kit))) assign.mutate(); }}>
        <h2 className="text-xl font-semibold">{t('agent.kit.title')}</h2>
        <Field label={t('agent.kit.code')} hint={t('agent.kit.hint')} value={kit} maxLength={12} autoCapitalize="characters" autoComplete="off" onChange={(e) => setKit(e.target.value)} className="font-mono uppercase tracking-widest" />
        {assign.isError ? <Alert kind="error">{t(problemRef(assign.error).key)}</Alert> : null}
        {assign.isSuccess ? <Alert kind="success">{t('agent.kit.done', { code: assign.data.code })}</Alert> : null}
        <Button type="submit" loading={assign.isPending} disabled={!validKitCode(normaliseKitCode(kit))}>{t('agent.kit.assign')}</Button>
      </form>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t('agent.listing.title')}</h2>
        {listing ? (
          <TemplateFlow
            submit={async (body) => unwrap(await auth.client.POST('/v1/agent/businesses/{business_id}/items/from-template', { params: { path }, body }))}
            onDone={() => setListing(false)}
          />
        ) : <Button variant="secondary" onClick={() => setListing(true)}>{t('agent.listing.add')}</Button>}
      </section>
    </div>
  );
}
