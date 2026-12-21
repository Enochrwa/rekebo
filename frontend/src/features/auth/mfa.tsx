'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import QRCode from 'qrcode';
import { useEffect, useState, type ReactNode } from 'react';
import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { isStaff } from '@/lib/permissions';

export const MFA_KEY = ['me', 'mfa'] as const;

export function useMfaStatus(enabled = true) {
  const auth = useAuthManager();
  return useQuery({
    queryKey: MFA_KEY,
    enabled,
    staleTime: 60_000,
    refetchOnWindowFocus: true,
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/mfa')),
  });
}

/** Staff tools stay closed until this device has passed its second step (the API enforces it too). */
export function MfaGate({ children }: { children: ReactNode }) {
  const { user } = useAuthState();
  const staff = isStaff(user?.roles);
  const status = useMfaStatus(staff);
  const t = useTranslations();
  if (!staff) return <>{children}</>;
  if (status.isPending) return <p role="status" className="p-6 text-gray-600">{t('repairs.loading')}</p>;
  if (status.isError || !status.data) return <main className="mx-auto max-w-md p-6"><Alert kind="error">{t('errors.generic')}</Alert></main>;
  if (!status.data.required || status.data.verified) return <>{children}</>;
  return (
    <main className="mx-auto max-w-md space-y-4 p-6">
      <h1 className="text-2xl font-bold">{t('mfa.title')}</h1>
      <Alert kind="info">{t(status.data.enrolled ? 'mfa.stepUpStaff' : 'mfa.requiredStaff')}</Alert>
      {status.data.enrolled ? <StepUpForm /> : <Enrol />}
    </main>
  );
}

function ErrorLine({ error }: { error: unknown }) {
  const t = useTranslations();
  if (!error) return null;
  const ref = problemRef(error);
  return <Alert kind="error">{t(ref.key, ref.values)}</Alert>;
}

export function StepUpForm({ onDone }: { onDone?: () => void }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [recovery, setRecovery] = useState(false);
  const [value, setValue] = useState('');
  const [left, setLeft] = useState<number | null>(null);
  const verify = useMutation({
    mutationFn: async () =>
      unwrap(await auth.client.POST('/v1/me/mfa/verify', { body: recovery ? { recovery_code: value.trim() } : { code: value.replace(/\s/g, '') } })),
    onSuccess: async (r) => {
      setLeft(r.recovery_codes_left ?? null);
      await qc.invalidateQueries({ queryKey: MFA_KEY });
      onDone?.();
    },
  });
  return (
    <form noValidate className="space-y-3" onSubmit={(e) => { e.preventDefault(); verify.mutate(); }}>
      <Field
        label={t(recovery ? 'mfa.recoveryLabel' : 'mfa.codeLabel')}
        inputMode={recovery ? 'text' : 'numeric'}
        autoComplete="one-time-code"
        autoCapitalize="none"
        maxLength={recovery ? 16 : 7}
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
      <ErrorLine error={verify.error} />
      {left !== null ? <Alert kind="success">{t('mfa.recoveryUsed', { count: left })}</Alert> : null}
      <Button type="submit" loading={verify.isPending} disabled={value.trim().length < 6}>{t('mfa.verify')}</Button>
      <button type="button" className="min-h-12 text-teal-700 underline" onClick={() => { setRecovery(!recovery); setValue(''); verify.reset(); }}>
        {t(recovery ? 'mfa.useCode' : 'mfa.useRecovery')}
      </button>
    </form>
  );
}

function Qr({ uri }: { uri: string }) {
  const t = useTranslations();
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    QRCode.toDataURL(uri, { errorCorrectionLevel: 'M', margin: 4, width: 240 }).then((u) => live && setSrc(u)).catch(() => undefined);
    return () => { live = false; };
  }, [uri]);
  // eslint-disable-next-line @next/next/no-img-element
  return src ? <img src={src} alt={t('mfa.qrLabel')} width={240} height={240} className="mx-auto rounded bg-white" /> : null;
}

export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const t = useTranslations();
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const text = codes.join('\n');
  return (
    <section className="space-y-3" aria-labelledby="rc-h">
      <h2 id="rc-h" className="text-lg font-semibold">{t('mfa.recoveryTitle')}</h2>
      <Alert kind="info">{t('mfa.recoveryWarn')}</Alert>
      <ul className="grid grid-cols-2 gap-2 rounded-lg bg-gray-100 p-3 font-mono text-base" aria-label={t('mfa.recoveryTitle')}>
        {codes.map((c) => <li key={c}>{c}</li>)}
      </ul>
      <div className="flex gap-2">
        <Button variant="secondary" onClick={async () => { await navigator.clipboard?.writeText(text); setCopied(true); }}>{copied ? t('mfa.copied') : t('mfa.recoveryCopy')}</Button>
        <a className="flex min-h-12 items-center rounded-lg border border-gray-300 px-4 font-semibold" download="rekebo-recovery-codes.txt" href={`data:text/plain;charset=utf-8,${encodeURIComponent(text)}`}>{t('mfa.recoveryDownload')}</a>
      </div>
      <label className="flex min-h-12 items-center gap-2"><input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} className="size-5" />{t('mfa.recoverySaved')}</label>
      <Button disabled={!saved} onClick={onDone}>{t('mfa.done')}</Button>
    </section>
  );
}

export function Enrol({ onDone }: { onDone?: () => void }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [code, setCode] = useState('');
  const [codes, setCodes] = useState<string[] | null>(null);
  const begin = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/me/mfa/enrol')) });
  const confirm = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/mfa/enrol/confirm', { body: { code: code.replace(/\s/g, '') } })),
    onSuccess: (r) => setCodes(r.recovery_codes),
  });
  if (codes) return <RecoveryCodes codes={codes} onDone={async () => { await qc.invalidateQueries({ queryKey: MFA_KEY }); onDone?.(); }} />;
  if (!begin.data) {
    return (
      <div className="space-y-3">
        <p className="text-gray-700">{t('mfa.intro')}</p>
        <ErrorLine error={begin.error} />
        <Button loading={begin.isPending} onClick={() => begin.mutate()}>{t('mfa.start')}</Button>
      </div>
    );
  }
  const spaced = begin.data.secret.replace(/(.{4})/g, '$1 ').trim();
  return (
    <form noValidate className="space-y-3" onSubmit={(e) => { e.preventDefault(); confirm.mutate(); }}>
      <p>{t('mfa.step1')}</p>
      <p>{t('mfa.step2')}</p>
      <Qr uri={begin.data.otpauth_uri} />
      <p className="text-sm text-gray-600">{t('mfa.secretLabel')}</p>
      <p className="break-all rounded bg-gray-100 p-2 font-mono text-base" data-testid="mfa-secret">{spaced}</p>
      <a className="inline-flex min-h-12 items-center text-teal-700 underline" href={begin.data.otpauth_uri}>{t('mfa.openApp')}</a>
      <p>{t('mfa.step3')}</p>
      <Field label={t('mfa.codeLabel')} inputMode="numeric" autoComplete="one-time-code" maxLength={7} value={code} onChange={(e) => setCode(e.target.value)} />
      <ErrorLine error={confirm.error} />
      <Button type="submit" loading={confirm.isPending} disabled={code.replace(/\s/g, '').length !== 6}>{t('mfa.confirm')}</Button>
    </form>
  );
}

/** Account → Security. Anyone may turn the second step on; staff cannot turn it off. */
export function SecurityPanel() {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const { user } = useAuthState();
  const status = useMfaStatus();
  const [mode, setMode] = useState<'idle' | 'enrol' | 'regen' | 'disable'>('idle');
  const [code, setCode] = useState('');
  const [fresh, setFresh] = useState<string[] | null>(null);
  const regen = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/mfa/recovery-codes', { body: { code } })),
    onSuccess: (r) => { setFresh(r.recovery_codes); setMode('idle'); setCode(''); },
  });
  const disable = useMutation({
    mutationFn: async () => { const r = await auth.client.DELETE('/v1/me/mfa', { body: { code } }); if (!r.response.ok) unwrap(r); },
    onSuccess: async () => { setMode('idle'); setCode(''); await qc.invalidateQueries({ queryKey: MFA_KEY }); },
  });
  const s = status.data;
  const staff = isStaff(user?.roles);
  return (
    <section aria-labelledby="sec-h" className="space-y-3">
      <h2 id="sec-h" className="text-lg font-semibold">{t('mfa.title')}</h2>
      {status.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {s ? <p>{t('mfa.status', { state: t(s.enrolled ? 'mfa.on' : 'mfa.off') })}{s.enrolled ? ` · ${t('mfa.codesLeft', { count: s.recovery_codes_left })}` : ''}</p> : null}
      {s?.locked_until ? <Alert kind="error">{t('mfa.locked', { time: new Date(s.locked_until).toLocaleTimeString() })}</Alert> : null}
      {fresh ? <RecoveryCodes codes={fresh} onDone={() => { setFresh(null); void qc.invalidateQueries({ queryKey: MFA_KEY }); }} /> : null}
      {s && !s.enrolled && mode !== 'enrol' ? <><p className="text-gray-700">{t('mfa.intro')}</p><Button onClick={() => setMode('enrol')}>{t('mfa.start')}</Button></> : null}
      {mode === 'enrol' ? <Enrol onDone={() => setMode('idle')} /> : null}
      {s?.enrolled && !fresh ? (
        <div className="space-y-3">
          {mode === 'idle' ? (
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={() => setMode('regen')}>{t('mfa.regenerate')}</Button>
              {staff && s.required ? <p className="text-sm text-gray-600">{t('mfa.staffCannotDisable')}</p> : <Button variant="secondary" onClick={() => setMode('disable')}>{t('mfa.disable')}</Button>}
            </div>
          ) : (
            <form noValidate className="space-y-3" onSubmit={(e) => { e.preventDefault(); (mode === 'regen' ? regen : disable).mutate(); }}>
              <p className="text-sm text-gray-700">{t(mode === 'regen' ? 'mfa.regenerateHint' : 'mfa.disableHint')}</p>
              <Field label={t('mfa.codeLabel')} inputMode="numeric" autoComplete="one-time-code" maxLength={7} value={code} onChange={(e) => setCode(e.target.value.replace(/\s/g, ''))} />
              <ErrorLine error={regen.error ?? disable.error} />
              <div className="flex gap-2">
                <Button type="submit" loading={regen.isPending || disable.isPending} disabled={code.length !== 6}>{t(mode === 'regen' ? 'mfa.regenerate' : 'mfa.disable')}</Button>
                <Button type="button" variant="secondary" onClick={() => { setMode('idle'); setCode(''); regen.reset(); disable.reset(); }}>{t('common.cancel')}</Button>
              </div>
            </form>
          )}
        </div>
      ) : null}
    </section>
  );
}
