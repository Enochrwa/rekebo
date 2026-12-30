'use client';

import { ApiError, unwrap, type ApiClient } from '@rekebo/api-client';
import { applyVoice, normaliseOtpCode, normalisePhone, voiceCorrections } from '@rekebo/validators';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useRouter } from 'next/navigation';
import { useRef, useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Field } from '@/components/ui/field';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { getPosition } from '@/lib/geo';
import { apiLang, publicClient } from '@/lib/public-client';
import { VoicePanel, type Heard } from './voice-panel';
import { emptyDraft, isComplete, toBody, uploadRequestPhoto, type RequestDraft } from './submit';

const selectClass = 'min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3 text-base';
const MAX_PHOTOS = 3;

/** S4-05: describe the problem first; prove the phone only at the moment of sending. */
export function RequestForm({ client = publicClient() }: { client?: ApiClient }) {
  const t = useTranslations();
  const router = useRouter();
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const [draft, setDraft] = useState<RequestDraft>(emptyDraft);
  const [photos, setPhotos] = useState<File[]>([]);
  const [locationFailed, setLocationFailed] = useState(false);
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [codeSent, setCodeSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Kept across retries: the OTP is single-use and the same submit must not create two requests.
  const guestToken = useRef<string | null>(null);
  const uploaded = useRef(new Map<File, string>());
  const attempt = useRef<{ body: string; key: string } | null>(null);
  const heard = useRef<Heard | null>(null);
  const set = (patch: Partial<RequestDraft>) => setDraft((d) => ({ ...d, ...patch }));

  const options = useQuery({
    queryKey: ['request-options'],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await client.GET('/v1/public/request-options', { params: { query: { lang: apiLang() } } })),
  });
  const districts = useQuery({
    queryKey: ['districts'],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await client.GET('/v1/admin-areas', { params: { query: { level: 'district', lang: apiLang() } } })),
  });
  const device = options.data?.find((o) => o.id === draft.categoryId);

  async function locate() {
    setLocationFailed(false);
    const c = await getPosition();
    if (c.ok) set({ coords: { lat: c.lat, lng: c.lng } });
    else setLocationFailed(true);
  }

  async function sendCode(e164: string) {
    const r = await client.POST('/v1/guest/otp', { params: { query: { lang: apiLang() } }, body: { phone: e164, channel: 'whatsapp' } });
    // "too soon" means an earlier code is still valid: let them type it.
    if (!r.response.ok && r.response.status !== 429) unwrap(r);
    setCodeSent(true);
  }

  async function send() {
    const who = signedIn
      ? { auth }
      : { guestToken: guestToken.current as string, client };
    const ids: string[] = [];
    for (const file of photos) {
      const id = uploaded.current.get(file) ?? (await uploadRequestPhoto(file, who));
      uploaded.current.set(file, id);
      ids.push(id);
    }
    const body = toBody(draft, ids);
    const serialized = JSON.stringify(body);
    if (attempt.current?.body !== serialized) attempt.current = { body: serialized, key: crypto.randomUUID() };
    const header = {
      'Idempotency-Key': attempt.current.key,
      ...(signedIn ? {} : { 'X-Guest-Token': guestToken.current as string }),
    };
    const created = unwrap(
      await (signedIn ? auth.client : client).POST('/v1/requests', { params: { header, query: { lang: apiLang() } }, body }),
    );
    if (signedIn && heard.current) {
      // Pilot measurement: which heard fields were changed. Never holds up the customer.
      void auth.client
        .POST('/v1/voice/attempts/{attempt_id}/outcome', {
          params: { path: { attempt_id: heard.current.attemptId } },
          body: { corrected: voiceCorrections(draft, heard.current.draft) },
        })
        .catch(() => undefined);
    }
    router.push(signedIn ? `/me/requests/${created.id}` : `/track/${created.track_token}`);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!isComplete(draft)) return setError(t('requests.incomplete'));
    const e164 = normalisePhone(phone);
    if (!signedIn && !guestToken.current && !e164) return setError(t('auth.errors.phoneInvalid'));
    setBusy(true);
    try {
      if (!signedIn && !guestToken.current) {
        const digits = normaliseOtpCode(code);
        if (!codeSent || !digits) return await sendCode(e164 as string);
        const session = unwrap(await client.POST('/v1/guest/verify', { body: { phone: e164 as string, code: digits } }));
        guestToken.current = session.guest_token;
      }
      await send();
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === 'guest.session_expired') {
          guestToken.current = null;
          uploaded.current.clear();
          setCodeSent(false);
          setCode('');
        }
        const ref = problemRef(err);
        setError(t(ref.key, ref.values));
      } else setError(t('requests.photoFailed'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="mx-auto max-w-md space-y-5 p-6 pb-16">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">{t('requests.title')}</h1>
        <p className="text-gray-600">{t('requests.intro')}</p>
      </header>

      {signedIn ? (
        <VoicePanel
          onHeard={(h) => {
            heard.current = h;
            setDraft((d) => applyVoice(d, h.draft, h.transcript));
          }}
        />
      ) : null}

      <label className="block space-y-1 text-sm font-medium">
        {t('requests.device')}
        <select className={selectClass} value={draft.categoryId} onChange={(e) => set({ categoryId: e.target.value, faultCode: '' })}>
          <option value="">{t('requests.choose')}</option>
          {(options.data ?? []).map((o) => (
            <option key={o.id} value={o.id}>{o.name}</option>
          ))}
        </select>
      </label>

      {device ? (
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">{t('requests.fault')}</legend>
          <div className="flex flex-wrap gap-2">
            {device.faults.map((f) => (
              <button
                key={f}
                type="button"
                aria-pressed={draft.faultCode === f}
                onClick={() => set({ faultCode: draft.faultCode === f ? '' : f })}
                className={`min-h-12 rounded-full border px-4 text-sm ${draft.faultCode === f ? 'border-teal-600 bg-teal-600 text-white' : 'border-gray-300 bg-white'}`}
              >
                {t(`requests.faults.${f}`)}
              </button>
            ))}
          </div>
        </fieldset>
      ) : null}

      <label className="block space-y-1 text-sm font-medium">
        {t('requests.description')}
        <textarea
          className="min-h-24 w-full rounded-lg border border-gray-300 p-3 text-base font-normal"
          maxLength={600}
          value={draft.description}
          onChange={(e) => set({ description: e.target.value })}
        />
        <span className="block font-normal text-gray-600">{t('requests.descriptionHint')}</span>
      </label>

      <label className="block space-y-1 text-sm font-medium">
        {t('requests.district')}
        <select className={selectClass} value={draft.districtId} onChange={(e) => set({ districtId: e.target.value })}>
          <option value="">{t('requests.choose')}</option>
          {(districts.data ?? []).map((d) => (
            <option key={d.id} value={d.id}>{d.name}</option>
          ))}
        </select>
      </label>
      <Button type="button" variant="secondary" onClick={() => void locate()}>
        {draft.coords ? t('requests.locationSet') : t('requests.useLocation')}
      </Button>
      {locationFailed ? <Alert>{t('requests.locationDenied')}</Alert> : null}

      <label className="block space-y-1 text-sm font-medium">
        {t('requests.urgency')}
        <select className={selectClass} value={draft.urgency} onChange={(e) => set({ urgency: e.target.value as RequestDraft['urgency'] })}>
          {(['today', 'this_week', 'flexible'] as const).map((u) => (
            <option key={u} value={u}>{t(`requests.urgencyOptions.${u}`)}</option>
          ))}
        </select>
      </label>

      <div className="space-y-2">
        <p className="text-sm font-medium">{t('requests.photos')}</p>
        <ul className="space-y-1">
          {photos.map((file, i) => (
            <li key={`${file.name}-${i}`} className="flex items-center justify-between gap-2 rounded-lg bg-gray-50 px-3">
              <span className="truncate text-sm">{file.name}</span>
              <button type="button" className="min-h-12 px-2 text-danger underline" aria-label={t('requests.removePhoto', { n: i + 1 })} onClick={() => setPhotos((p) => p.filter((_, x) => x !== i))}>×</button>
            </li>
          ))}
        </ul>
        {photos.length < MAX_PHOTOS ? (
          <label className="inline-flex min-h-12 cursor-pointer items-center rounded-lg border border-gray-300 px-4 text-sm font-semibold focus-within:outline-2">
            {t('requests.addPhoto')}
            <input
              type="file"
              accept="image/*"
              className="sr-only"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) setPhotos((p) => [...p, file].slice(0, MAX_PHOTOS));
                e.target.value = '';
              }}
            />
          </label>
        ) : null}
      </div>

      <div className="space-y-2">
        <Checkbox label={t('requests.sharePhone')} checked={draft.sharePhone} onChange={(e) => set({ sharePhone: e.target.checked })} />
        <Checkbox label={t('requests.notifyWhatsapp')} checked={draft.whatsapp} onChange={(e) => set({ whatsapp: e.target.checked })} />
        <Checkbox label={t('requests.notifySms')} checked={draft.sms} onChange={(e) => set({ sms: e.target.checked })} />
        <Checkbox label={t('requests.terms')} checked={draft.acceptTerms} onChange={(e) => set({ acceptTerms: e.target.checked })} />
      </div>

      {signedIn ? null : (
        <div className="space-y-3">
          <Field label={t('requests.phone')} hint={t('requests.phoneHint')} type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => { setPhone(e.target.value); setCodeSent(false); guestToken.current = null; uploaded.current.clear(); }} />
          {codeSent ? <Field label={t('requests.code')} inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} /> : null}
        </div>
      )}

      {error ? <Alert kind="error">{error}</Alert> : null}
      <Button type="submit" loading={busy}>
        {signedIn || codeSent ? t('requests.send') : t('requests.sendCode')}
      </Button>
    </form>
  );
}
