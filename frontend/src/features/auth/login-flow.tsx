'use client';

import { ApiError, unwrap, type ConsentGrant } from '@rekebo/api-client';
import { normalisePhone, normaliseOtpCode } from '@rekebo/validators';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Field } from '@/components/ui/field';
import { useAuthManager } from './auth-provider';
import { messageFor, type MessageRef } from './errors';
import { useCountdown } from './use-countdown';

type Step = 'phone' | 'code' | 'consent';
type Channel = 'whatsapp' | 'sms';
const OPTIONAL_PURPOSES = ['marketing', 'analytics'] as const;

export function LoginFlow({ onSignedIn }: { onSignedIn: () => void }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const [step, setStep] = useState<Step>('phone');
  const [phoneInput, setPhoneInput] = useState('');
  const [channel, setChannel] = useState<Channel>('whatsapp');
  const [code, setCode] = useState('');
  const [error, setError] = useState<MessageRef | null>(null);
  const [busy, setBusy] = useState(false);
  const [cooldown, startCooldown] = useCountdown();
  const [accepted, setAccepted] = useState({ terms: false, privacy: false, age: false });
  const [optional, setOptional] = useState<Record<string, boolean>>({});
  const e164 = normalisePhone(phoneInput);
  const show = (m: MessageRef) => t(m.key, m.values);

  const purposes = useQuery({
    queryKey: ['consent-purposes'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/meta/consent-purposes')),
    enabled: step === 'consent',
    staleTime: 60_000,
  });

  async function sendCode(e?: FormEvent) {
    e?.preventDefault();
    setError(null);
    if (!e164) return setError({ key: 'auth.errors.phoneInvalid' });
    setBusy(true);
    try {
      const res = await auth.requestOtp(e164, channel);
      startCooldown(res.resend_after);
      setCode('');
      setStep('code');
    } catch (err) {
      if (err instanceof ApiError && err.code === 'otp.too_soon') {
        startCooldown(err.retryAfter ?? 30); // the earlier code is still valid: let them enter it
        setStep('code');
      } else setError(messageFor(err));
    } finally {
      setBusy(false);
    }
  }

  async function verify(digits: string, consents?: ConsentGrant[]) {
    if (!e164) return;
    setError(null);
    setBusy(true);
    try {
      await auth.verifyOtp({
        phone: e164,
        code: digits,
        deviceLabel: 'Web',
        ...(consents ? { consents, ageConfirmed: accepted.age } : {}),
      });
      onSignedIn();
    } catch (err) {
      if (err instanceof ApiError && err.code === 'consent.required') setStep('consent');
      else {
        setError(messageFor(err));
        if (err instanceof ApiError && err.code === 'otp.expired') setCode('');
      }
    } finally {
      setBusy(false);
    }
  }

  // Auto-submit as soon as 6 digits are in (SMS autofill friendly).
  const submitted = useRef('');
  useEffect(() => {
    const digits = normaliseOtpCode(code);
    if (step === 'code' && digits && submitted.current !== digits && !busy) {
      submitted.current = digits;
      void verify(digits);
    }
    if (!digits) submitted.current = '';
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code, step]);

  function submitConsent(e: FormEvent) {
    e.preventDefault();
    const digits = normaliseOtpCode(code);
    if (!digits || !purposes.data) return;
    const version = (p: string) => purposes.data!.find((x) => x.purpose === p)?.version ?? 1;
    const granted = [
      'terms',
      'privacy',
      ...OPTIONAL_PURPOSES.filter((p) => optional[p]),
      ...(optional['messaging'] ? [channel === 'sms' ? 'messaging_sms' : 'messaging_whatsapp'] : []),
    ];
    void verify(
      digits,
      granted.map((purpose) => ({ purpose, version: version(purpose), granted: true })),
    );
  }

  const errorBox = error ? <Alert kind="error">{show(error)}</Alert> : null;

  if (step === 'phone') {
    return (
      <form onSubmit={sendCode} className="space-y-5" noValidate>
        <header className="space-y-1">
          <h1 className="text-2xl font-bold">{t('auth.signIn.title')}</h1>
          <p className="text-gray-600">{t('auth.signIn.subtitle')}</p>
        </header>
        <Field
          label={t('auth.signIn.phoneLabel')}
          hint={t('auth.signIn.phoneHint')}
          type="tel"
          inputMode="tel"
          autoComplete="tel"
          autoFocus
          placeholder={t('auth.signIn.phonePlaceholder')}
          value={phoneInput}
          onChange={(e) => setPhoneInput(e.target.value)}
          error={error?.key === 'auth.errors.phoneInvalid' ? show(error) : null}
        />
        <fieldset className="space-y-1">
          <legend className="text-sm font-medium text-gray-800">{t('auth.signIn.channelLabel')}</legend>
          <div className="flex gap-3">
            {(['whatsapp', 'sms'] as const).map((c) => (
              <label key={c} className="flex min-h-12 flex-1 items-center gap-2 rounded-lg border border-gray-300 px-3 has-[:checked]:border-teal-600 has-[:checked]:bg-teal-50">
                <input type="radio" name="channel" value={c} checked={channel === c} onChange={() => setChannel(c)} className="accent-teal-600" />
                {t(`auth.signIn.${c}`)}
              </label>
            ))}
          </div>
        </fieldset>
        {error?.key !== 'auth.errors.phoneInvalid' ? errorBox : null}
        <Button type="submit" loading={busy}>
          {t('auth.signIn.submit')}
        </Button>
      </form>
    );
  }

  if (step === 'code') {
    return (
      <form onSubmit={(e) => { e.preventDefault(); const d = normaliseOtpCode(code); if (d) void verify(d); }} className="space-y-5" noValidate>
        <header className="space-y-1">
          <h1 className="text-2xl font-bold">{t('auth.verify.title')}</h1>
          <p className="text-gray-600">{t('auth.verify.subtitle', { phone: e164 ?? phoneInput })}</p>
        </header>
        <Field
          label={t('auth.verify.codeLabel')}
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9]*"
          maxLength={9}
          autoFocus
          value={code}
          onChange={(e) => setCode(e.target.value)}
          className="text-center text-2xl tracking-[0.5em]"
        />
        {errorBox}
        <Button type="submit" loading={busy} disabled={!normaliseOtpCode(code)}>
          {t('auth.verify.submit')}
        </Button>
        <div className="flex flex-col gap-2">
          <Button type="button" variant="ghost" disabled={cooldown > 0 || busy} onClick={() => void sendCode()}>
            {cooldown > 0 ? t('auth.verify.resendIn', { seconds: cooldown }) : t('auth.verify.resend')}
          </Button>
          <Button type="button" variant="ghost" onClick={() => { setStep('phone'); setError(null); }}>
            {t('auth.verify.changeNumber')}
          </Button>
        </div>
      </form>
    );
  }

  const ready = accepted.terms && accepted.privacy && accepted.age && !!purposes.data;
  return (
    <form onSubmit={submitConsent} className="space-y-5" noValidate>
      <header className="space-y-1">
        <h1 className="text-2xl font-bold">{t('auth.consent.title')}</h1>
        <p className="text-gray-600">{t('auth.consent.intro')}</p>
      </header>
      <div className="space-y-1">
        <Checkbox checked={accepted.terms} onChange={(e) => setAccepted({ ...accepted, terms: e.target.checked })} label={t('auth.consent.terms')} />
        <Checkbox checked={accepted.privacy} onChange={(e) => setAccepted({ ...accepted, privacy: e.target.checked })} label={t('auth.consent.privacy')} />
        <Checkbox checked={accepted.age} onChange={(e) => setAccepted({ ...accepted, age: e.target.checked })} label={t('auth.consent.age')} />
      </div>
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium text-gray-800">{t('auth.consent.optionalTitle')}</legend>
        {/* Optional consents are never pre-ticked. */}
        <Checkbox
          checked={!!optional['messaging']}
          onChange={(e) => setOptional({ ...optional, messaging: e.target.checked })}
          label={t(`consent.purposes.${channel === 'sms' ? 'messaging_sms' : 'messaging_whatsapp'}.title`)}
          description={t(`consent.purposes.${channel === 'sms' ? 'messaging_sms' : 'messaging_whatsapp'}.description`)}
        />
        {OPTIONAL_PURPOSES.map((p) => (
          <Checkbox key={p} checked={!!optional[p]} onChange={(e) => setOptional({ ...optional, [p]: e.target.checked })} label={t(`consent.purposes.${p}.title`)} description={t(`consent.purposes.${p}.description`)} />
        ))}
      </fieldset>
      {purposes.isError ? <Alert kind="error">{t('auth.errors.network')}</Alert> : errorBox}
      <Button type="submit" loading={busy} disabled={!ready}>
        {t('auth.consent.submit')}
      </Button>
    </form>
  );
}
