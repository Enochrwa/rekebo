'use client';

import { unwrap } from '@rekebo/api-client';
import { normaliseOtpCode, normalisePhone } from '@rekebo/validators';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { problemRef } from '@/lib/api-errors';
import { apiLang, publicClient } from '@/lib/public-client';

/** Someone holding only a tracking link proves the phone with a one-time code before acting. */
export function GuestGate({ onVerified, prompt }: { onVerified: (guestToken: string) => void; prompt: string }) {
  const tq = useTranslations('quotes');
  const t = useTranslations();
  const pub = publicClient();
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ReturnType<typeof problemRef> | null>(null);

  async function send() {
    const e164 = normalisePhone(phone);
    if (!e164) return setProblem({ key: 'auth.errors.phoneInvalid' });
    setProblem(null);
    const r = await pub.POST('/v1/guest/otp', { params: { query: { lang: apiLang() } }, body: { phone: e164, channel: 'whatsapp' } });
    if (!r.response.ok && r.response.status !== 429) unwrap(r);
    setSent(true);
  }
  async function verify() {
    const e164 = normalisePhone(phone);
    const digits = normaliseOtpCode(code);
    if (!e164 || !digits) return setProblem({ key: 'auth.errors.codeFormat' });
    setBusy(true);
    try {
      const session = unwrap(await pub.POST('/v1/guest/verify', { body: { phone: e164, code: digits } }));
      onVerified(session.guest_token);
    } catch (e) {
      setProblem(problemRef(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div role="dialog" aria-modal="false" aria-label={prompt} className="space-y-3 rounded-lg border border-teal-600 p-3">
      <p className="font-semibold">{prompt}</p>
      <p className="text-sm">{tq('verifyHelp')}</p>
      <Field label={tq('phone')} type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => { setPhone(e.target.value); setSent(false); }} />
      {sent ? (
        <>
          <Field label={tq('code')} inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} />
          <Button loading={busy} onClick={() => void verify()}>{t('common.continue')}</Button>
        </>
      ) : (
        <Button onClick={() => void send()}>{tq('sendCode')}</Button>
      )}
      {problem ? <Alert kind="error">{t(problem.key as never, problem.values as never)}</Alert> : null}
    </div>
  );
}
