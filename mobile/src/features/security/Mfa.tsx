import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { Linking, Share, Text, View } from 'react-native';
import { useAuthManager, useAuthState } from '@/auth/auth-provider';
import { QrCode } from '@/features/quotes/QrCode';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, ErrorBanner, Heading, Loading, Muted, TextField, useTheme } from '@/ui';

export const MFA_KEY = ['me', 'mfa'] as const;
const STAFF = ['admin', 'moderator', 'agent'];
export const isStaffUser = (roles: readonly string[] | undefined): boolean => !!roles?.some((r) => STAFF.includes(r));

export function useMfaStatus(enabled = true) {
  const auth = useAuthManager();
  return useQuery({ queryKey: MFA_KEY, enabled, staleTime: 60_000, queryFn: async () => unwrap(await auth.client.GET('/v1/me/mfa')) });
}

/** Field-agent screens stay closed until this phone has passed its second step (the API enforces it too). */
export function MfaGate({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const state = useAuthState();
  const staff = isStaffUser(state.status === 'authenticated' ? state.user?.roles : undefined);
  const q = useMfaStatus(staff);
  if (!staff) return <>{children}</>;
  if (q.isPending) return <Loading />;
  if (q.isError || !q.data) return <View style={{ padding: 16 }}><ErrorBanner error={q.error} /></View>;
  if (!q.data.required || q.data.verified) return <>{children}</>;
  return (
    <View style={{ flex: 1, padding: 16, gap: 14 }} testID="mfa-gate">
      <Heading>{t('mfa.title')}</Heading>
      <Banner kind="info">{t(q.data.enrolled ? 'mfa.stepUpStaff' : 'mfa.requiredStaff')}</Banner>
      {q.data.enrolled ? <StepUp /> : <Enrol />}
    </View>
  );
}

export function StepUp({ onDone }: { onDone?: () => void }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [recovery, setRecovery] = useState(false);
  const [value, setValue] = useState('');
  const [left, setLeft] = useState<number | null>(null);
  const verify = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/mfa/verify', { body: recovery ? { recovery_code: value.trim() } : { code: value.replace(/\s/g, '') } })),
    onSuccess: async (r) => { setLeft(r.recovery_codes_left ?? null); await qc.invalidateQueries({ queryKey: MFA_KEY }); onDone?.(); },
  });
  return (
    <View style={{ gap: 12 }}>
      <TextField label={t(recovery ? 'mfa.recoveryLabel' : 'mfa.codeLabel')} value={value} onChangeText={setValue} keyboardType={recovery ? 'default' : 'number-pad'} autoCapitalize="none" autoCorrect={false} maxLength={recovery ? 16 : 7} textContentType="oneTimeCode" testID="mfa-code" />
      {verify.error ? <ErrorBanner error={verify.error} /> : null}
      {left !== null ? <Banner kind="success">{t('mfa.recoveryUsed', { count: left })}</Banner> : null}
      <Button title={t('mfa.verify')} loading={verify.isPending} disabled={value.trim().length < 6} onPress={() => verify.mutate()} testID="mfa-verify" />
      <Button variant="ghost" title={t(recovery ? 'mfa.useCode' : 'mfa.useRecovery')} onPress={() => { setRecovery(!recovery); setValue(''); verify.reset(); }} testID="mfa-toggle-recovery" />
    </View>
  );
}

export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const { t } = useI18n();
  const th = useTheme();
  const [saved, setSaved] = useState(false);
  return (
    <View style={{ gap: 12 }} testID="recovery-codes">
      <Text accessibilityRole="header" style={{ fontWeight: '700', fontSize: 18, color: th.text }}>{t('mfa.recoveryTitle')}</Text>
      <Banner kind="info">{t('mfa.recoveryWarn')}</Banner>
      <View style={{ gap: 6, backgroundColor: th.card, padding: 12, borderRadius: 8 }}>
        {codes.map((c) => <Text key={c} selectable style={{ fontFamily: 'monospace', fontSize: 17, color: th.text }}>{c}</Text>)}
      </View>
      <Button variant="secondary" title={t('mfa.recoveryCopy')} onPress={() => void Share.share({ message: codes.join('\n'), title: 'rekebo-recovery-codes' })} testID="recovery-share" />
      <Button variant={saved ? 'secondary' : 'primary'} title={t('mfa.recoverySaved')} onPress={() => setSaved(!saved)} testID="recovery-saved" />
      <Button title={t('mfa.done')} disabled={!saved} onPress={onDone} testID="recovery-done" />
    </View>
  );
}

export function Enrol({ onDone }: { onDone?: () => void }) {
  const { t } = useI18n();
  const th = useTheme();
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
      <View style={{ gap: 12 }}>
        <Muted>{t('mfa.intro')}</Muted>
        {begin.error ? <ErrorBanner error={begin.error} /> : null}
        <Button title={t('mfa.start')} loading={begin.isPending} onPress={() => begin.mutate()} testID="mfa-start" />
      </View>
    );
  }
  const uri = begin.data.otpauth_uri;
  return (
    <View style={{ gap: 12 }}>
      <Text style={{ color: th.text }}>{t('mfa.step1')}</Text>
      <Text style={{ color: th.text }}>{t('mfa.step2')}</Text>
      <QrCode value={uri} label={t('mfa.qrLabel')} />
      <Muted>{t('mfa.secretLabel')}</Muted>
      <Text selectable testID="mfa-secret" style={{ fontFamily: 'monospace', fontSize: 17, color: th.text }}>{begin.data.secret.replace(/(.{4})/g, '$1 ').trim()}</Text>
      <Button variant="secondary" title={t('mfa.openApp')} onPress={() => void Linking.openURL(uri).catch(() => undefined)} testID="mfa-open-app" />
      <Text style={{ color: th.text }}>{t('mfa.step3')}</Text>
      <TextField label={t('mfa.codeLabel')} value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={7} textContentType="oneTimeCode" testID="mfa-code" />
      {confirm.error ? <ErrorBanner error={confirm.error} /> : null}
      <Button title={t('mfa.confirm')} loading={confirm.isPending} disabled={code.replace(/\s/g, '').length !== 6} onPress={() => confirm.mutate()} testID="mfa-confirm" />
    </View>
  );
}

/** Account → Security: anyone may turn the second step on; staff cannot turn it off. */
export function SecuritySection() {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const state = useAuthState();
  const status = useMfaStatus();
  const [mode, setMode] = useState<'idle' | 'enrol' | 'regen' | 'disable'>('idle');
  const [code, setCode] = useState('');
  const [fresh, setFresh] = useState<string[] | null>(null);
  const reset = () => { setMode('idle'); setCode(''); };
  const regen = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/me/mfa/recovery-codes', { body: { code } })),
    onSuccess: (r) => { setFresh(r.recovery_codes); reset(); },
  });
  const disable = useMutation({
    mutationFn: async () => { const r = await auth.client.DELETE('/v1/me/mfa', { body: { code } }); if (!r.response.ok) unwrap(r); },
    onSuccess: async () => { reset(); await qc.invalidateQueries({ queryKey: MFA_KEY }); },
  });
  const s = status.data;
  const staff = isStaffUser(state.status === 'authenticated' ? state.user?.roles : undefined);
  return (
    <View style={{ gap: 10 }} testID="security-section">
      <Text accessibilityRole="header" style={{ fontWeight: '700', fontSize: 18, color: th.text }}>{t('mfa.title')}</Text>
      {status.isError ? <ErrorBanner error={status.error} /> : null}
      {s ? <Muted>{`${t('mfa.status', { state: t(s.enrolled ? 'mfa.on' : 'mfa.off') })}${s.enrolled ? ` · ${t('mfa.codesLeft', { count: s.recovery_codes_left })}` : ''}`}</Muted> : null}
      {fresh ? <RecoveryCodes codes={fresh} onDone={() => { setFresh(null); void qc.invalidateQueries({ queryKey: MFA_KEY }); }} /> : null}
      {s && !s.enrolled && mode !== 'enrol' ? <><Muted>{t('mfa.intro')}</Muted><Button title={t('mfa.start')} onPress={() => setMode('enrol')} testID="security-start" /></> : null}
      {mode === 'enrol' ? <Enrol onDone={reset} /> : null}
      {s?.enrolled && !fresh ? (
        mode === 'idle' ? (
          <View style={{ gap: 8 }}>
            <Button variant="secondary" title={t('mfa.regenerate')} onPress={() => setMode('regen')} testID="security-regen" />
            {staff && s.required ? <Muted>{t('mfa.staffCannotDisable')}</Muted> : <Button variant="secondary" title={t('mfa.disable')} onPress={() => setMode('disable')} testID="security-disable" />}
          </View>
        ) : (
          <View style={{ gap: 8 }}>
            <Muted>{t(mode === 'regen' ? 'mfa.regenerateHint' : 'mfa.disableHint')}</Muted>
            <TextField label={t('mfa.codeLabel')} value={code} onChangeText={(v) => setCode(v.replace(/\s/g, ''))} keyboardType="number-pad" maxLength={6} textContentType="oneTimeCode" testID="security-code" />
            {regen.error || disable.error ? <ErrorBanner error={regen.error ?? disable.error} /> : null}
            <Button title={t(mode === 'regen' ? 'mfa.regenerate' : 'mfa.disable')} loading={regen.isPending || disable.isPending} disabled={code.length !== 6} onPress={() => (mode === 'regen' ? regen : disable).mutate()} testID="security-confirm" />
            <Button variant="ghost" title={t('common.cancel')} onPress={() => { reset(); regen.reset(); disable.reset(); }} />
          </View>
        )
      ) : null}
    </View>
  );
}
