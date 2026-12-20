import { useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { ApiError, messageFor, unwrap, type ConsentGrant, type MessageRef } from '@rekebo/api-client';
import { normaliseOtpCode, normalisePhone } from '@rekebo/validators';
import { useQuery } from '@tanstack/react-query';
import { deviceLabel } from '@/lib/api';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, SwitchRow, TextField, useTheme } from '@/ui';
import { useAuthManager } from './auth-provider';

type Step = 'phone' | 'code' | 'consent';
type Channel = 'whatsapp' | 'sms';

export function LoginFlow() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const [step, setStep] = useState<Step>('phone');
  const [phoneInput, setPhoneInput] = useState('');
  const [channel, setChannel] = useState<Channel>('whatsapp');
  const [code, setCode] = useState('');
  const [error, setError] = useState<MessageRef | null>(null);
  const [busy, setBusy] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [accepted, setAccepted] = useState({ terms: false, privacy: false, age: false });
  const [optional, setOptional] = useState<Record<string, boolean>>({});
  const e164 = normalisePhone(phoneInput);
  const show = (m: MessageRef) => t(m.key, m.values);

  useEffect(() => {
    if (cooldown <= 0) return;
    const id = setTimeout(() => setCooldown((s) => s - 1), 1000);
    return () => clearTimeout(id);
  }, [cooldown]);

  const purposes = useQuery({
    queryKey: ['consent-purposes'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/meta/consent-purposes')),
    enabled: step === 'consent',
    staleTime: 60_000,
  });

  async function sendCode() {
    setError(null);
    if (!e164) return setError({ key: 'auth.errors.phoneInvalid' });
    setBusy(true);
    try {
      const res = await auth.requestOtp(e164, channel);
      setCooldown(res.resend_after);
      setCode('');
      setStep('code');
    } catch (err) {
      if (err instanceof ApiError && err.code === 'otp.too_soon') {
        setCooldown(err.retryAfter ?? 30); // the earlier code is still valid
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
        deviceLabel: deviceLabel(),
        ...(consents ? { consents, ageConfirmed: accepted.age } : {}),
      });
      // The root layout swaps to the signed-in stack when the auth state changes.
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

  function submitConsent() {
    const digits = normaliseOtpCode(code);
    if (!digits || !purposes.data) return;
    const version = (p: string) => purposes.data!.find((x) => x.purpose === p)?.version ?? 1;
    const msgPurpose = channel === 'sms' ? 'messaging_sms' : 'messaging_whatsapp';
    const granted = [
      'terms',
      'privacy',
      ...(['marketing', 'analytics'] as const).filter((p) => optional[p]),
      ...(optional['messaging'] ? [msgPurpose] : []),
    ];
    void verify(digits, granted.map((purpose) => ({ purpose, version: version(purpose), granted: true })));
  }

  const errorBox = error ? <Banner kind="error">{show(error)}</Banner> : null;
  const heading = (title: string, sub?: string) => (
    <View style={{ gap: 4 }}>
      <Text accessibilityRole="header" style={{ fontSize: 24, fontWeight: '700', color: th.text }}>{title}</Text>
      {sub ? <Text style={{ color: th.textMuted, fontSize: 16 }}>{sub}</Text> : null}
    </View>
  );

  return (
    <ScrollView contentContainerStyle={{ padding: 24, gap: 20, flexGrow: 1, justifyContent: 'center' }} keyboardShouldPersistTaps="handled">
      {step === 'phone' ? (
        <>
          {heading(t('auth.signIn.title'), t('auth.signIn.subtitle'))}
          <TextField
            label={t('auth.signIn.phoneLabel')}
            hint={t('auth.signIn.phoneHint')}
            keyboardType="phone-pad"
            testID="phone-input"
            textContentType="telephoneNumber"
            autoComplete="tel"
            placeholder={t('auth.signIn.phonePlaceholder')}
            value={phoneInput}
            onChangeText={setPhoneInput}
            error={error?.key === 'auth.errors.phoneInvalid' ? show(error) : null}
          />
          <View style={{ gap: 4 }}>
            <Text style={{ color: th.text, fontSize: 14, fontWeight: '500' }}>{t('auth.signIn.channelLabel')}</Text>
            <View style={{ flexDirection: 'row', gap: 12 }}>
              {(['whatsapp', 'sms'] as const).map((c) => (
                <Pressable
                  key={c}
                  accessibilityRole="radio"
                  accessibilityState={{ selected: channel === c }}
                  accessibilityLabel={t(`auth.signIn.${c}`)}
                  onPress={() => setChannel(c)}
                  style={{ flex: 1, minHeight: th.touchTarget, borderWidth: 1, borderRadius: 10, alignItems: 'center', justifyContent: 'center', borderColor: channel === c ? th.primary : th.border, backgroundColor: channel === c ? th.card : 'transparent' }}
                >
                  <Text style={{ color: th.text }}>{t(`auth.signIn.${c}`)}</Text>
                </Pressable>
              ))}
            </View>
          </View>
          {error?.key !== 'auth.errors.phoneInvalid' ? errorBox : null}
          <Button title={t('auth.signIn.submit')} onPress={() => void sendCode()} loading={busy} testID="send-code" />
        </>
      ) : null}

      {step === 'code' ? (
        <>
          {heading(t('auth.verify.title'), t('auth.verify.subtitle', { phone: e164 ?? phoneInput }))}
          <TextField
            label={t('auth.verify.codeLabel')}
            keyboardType="number-pad"
            testID="otp-input"
            textContentType="oneTimeCode"
            autoComplete="sms-otp"
            maxLength={9}
            autoFocus
            value={code}
            onChangeText={setCode}
            style={{ textAlign: 'center', fontSize: 24, letterSpacing: 8 }}
          />
          {errorBox}
          <Button title={t('auth.verify.submit')} testID="verify-code" loading={busy} disabled={!normaliseOtpCode(code)} onPress={() => { const d = normaliseOtpCode(code); if (d) void verify(d); }} />
          <Button
            variant="ghost"
            disabled={cooldown > 0 || busy}
            title={cooldown > 0 ? t('auth.verify.resendIn', { seconds: cooldown }) : t('auth.verify.resend')}
            onPress={() => void sendCode()}
          />
          <Button variant="ghost" title={t('auth.verify.changeNumber')} onPress={() => { setStep('phone'); setError(null); }} />
        </>
      ) : null}

      {step === 'consent' ? (
        <>
          {heading(t('auth.consent.title'), t('auth.consent.intro'))}
          <SwitchRow label={t('auth.consent.terms')} value={accepted.terms} onValueChange={(v) => setAccepted({ ...accepted, terms: v })} />
          <SwitchRow label={t('auth.consent.privacy')} value={accepted.privacy} onValueChange={(v) => setAccepted({ ...accepted, privacy: v })} />
          <SwitchRow label={t('auth.consent.age')} value={accepted.age} onValueChange={(v) => setAccepted({ ...accepted, age: v })} />
          <Text style={{ color: th.text, fontSize: 14, fontWeight: '500' }}>{t('auth.consent.optionalTitle')}</Text>
          {/* Optional consents are never pre-selected. */}
          {(() => {
            const mp = channel === 'sms' ? 'messaging_sms' : 'messaging_whatsapp';
            return <SwitchRow label={t(`consent.purposes.${mp}.title`)} description={t(`consent.purposes.${mp}.description`)} value={!!optional['messaging']} onValueChange={(v) => setOptional({ ...optional, messaging: v })} />;
          })()}
          {(['marketing', 'analytics'] as const).map((p) => (
            <SwitchRow key={p} label={t(`consent.purposes.${p}.title`)} description={t(`consent.purposes.${p}.description`)} value={!!optional[p]} onValueChange={(v) => setOptional({ ...optional, [p]: v })} />
          ))}
          {purposes.isError ? <Banner kind="error">{t('auth.errors.network')}</Banner> : errorBox}
          <Button title={t('auth.consent.submit')} loading={busy} disabled={!(accepted.terms && accepted.privacy && accepted.age && purposes.data)} onPress={submitConsent} />
        </>
      ) : null}
    </ScrollView>
  );
}
