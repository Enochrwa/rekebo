import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, ErrorBanner, Heading, Loading, Muted, TextField, useTheme } from '@/ui';
import { month } from './model';

type Review = components['schemas']['CommissionReviewOut'];
const KEY = ['admin-commission'];

function useTt() {
  return useI18n().t as unknown as T;
}

function ReviewCard({ r }: { r: Review }) {
  const tt = useTt();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [note, setNote] = useState('');
  const [ref, setRef] = useState('');
  const path = { review_id: r.id };
  const act = useMutation({ mutationFn: (run: () => Promise<unknown>) => run(), onSuccess: () => qc.invalidateQueries({ queryKey: KEY }) });
  const decide = (outcome: 'upheld' | 'rejected') =>
    act.mutate(() => call(auth.client.POST('/v1/admin/billing/commission/reviews/{review_id}/decide', { params: { path }, body: { outcome, note: note.trim() } })));
  return (
    <Card testID={`review-${r.id}`}>
      <View style={{ gap: 8 }}>
        <Text style={{ color: th.text, fontWeight: '700' }}>{`${r.business_name} · ${tt(`commission.reason.${r.reason}`)}`}</Text>
        <Muted>{r.note}</Muted>
        <Muted>{`${tt(`commission.status.${r.status}`)} · ${tt('commission.taken', { amount: money(r.charged) })}`}</Muted>
        {act.error ? <ErrorBanner error={act.error} /> : null}
        {r.status === 'open' ? (
          <>
            <TextField label={tt('commission.admin.decisionNote')} value={note} onChangeText={setNote} maxLength={300} />
            <Button testID={`uphold-${r.id}`} title={tt('commission.admin.uphold')} disabled={note.trim().length < 3} loading={act.isPending} onPress={() => decide('upheld')} />
            <Button variant="secondary" title={tt('commission.admin.reject')} disabled={note.trim().length < 3} loading={act.isPending} onPress={() => decide('rejected')} />
          </>
        ) : null}
        {r.owed > 0 ? (
          <>
            <Text style={{ color: th.text, fontWeight: '700' }}>{tt('commission.admin.owed', { amount: money(r.owed) })}</Text>
            <Muted>{tt('commission.admin.rebateHelp')}</Muted>
            <TextField label={tt('commission.admin.providerRef')} value={ref} onChangeText={(v) => setRef(v.replace(/[^A-Za-z0-9._-]/g, ''))} autoCapitalize="none" maxLength={40} />
            <Button variant="secondary" title={tt('commission.admin.record')} disabled={ref.length < 4} loading={act.isPending} onPress={() => act.mutate(() => call(auth.client.POST('/v1/admin/billing/commission/reviews/{review_id}/rebate', { params: { path }, body: { provider_ref: ref } })))} />
          </>
        ) : null}
      </View>
    </Card>
  );
}

/** The Stage 6 gate, this month's commission and the challenges. CSV export is on the web. */
export function AdminCommissionScreen() {
  const tt = useTt();
  const th = useTheme();
  const auth = useAuthManager();
  const now = month();
  const gate = useQuery({ queryKey: [...KEY, 'gate'], queryFn: () => call(auth.client.GET('/v1/admin/billing/stage-gate')) });
  const report = useQuery({ queryKey: [...KEY, 'report', now], queryFn: () => call(auth.client.GET('/v1/admin/billing/commission', { params: { query: { month: now } } })) });
  const reviews = useQuery({ queryKey: [...KEY, 'reviews'], queryFn: () => call(auth.client.GET('/v1/admin/billing/commission/reviews')) });
  const audit = useQuery({ queryKey: [...KEY, 'audit'], queryFn: () => call(auth.client.GET('/v1/admin/billing/commission/audit')) });
  const error = gate.error ?? report.error ?? reviews.error ?? audit.error;
  const list = Array.isArray(reviews.data) ? reviews.data : [];
  const heading = (text: string) => <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{text}</Text>;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{tt('commission.admin.title')}</Heading>
      {gate.isPending ? <Loading /> : null}
      {error ? <ErrorBanner error={error} /> : null}
      {gate.data?.checks ? (
        <>
          {heading(tt('commission.gate.title'))}
          <Muted>{tt(gate.data.passed ? 'commission.gate.passed' : 'commission.gate.notPassed')}</Muted>
          {gate.data.checks.map((c) => (
            <Card key={c.key} testID={`gate-${c.key}`}>
              <Text style={{ color: th.text }}>{`${tt(`commission.gate.check.${c.key}`)}: ${tt(`commission.gate.status.${c.status}`)}`}</Text>
              {c.sample !== null ? <Muted>{tt('commission.gate.value', { value: c.value === null ? '–' : `${c.value}%`, sample: c.sample })}</Muted> : null}
            </Card>
          ))}
        </>
      ) : null}
      {report.data?.totals ? (
        <>
          {heading(`${tt('commission.title')} · ${report.data.month}`)}
          <Muted>{report.data.enabled ? tt('commission.admin.on', { rate: `${report.data.rate_bps / 100}%` }) : tt('commission.admin.off')}</Muted>
          <Muted>{`${tt('commission.admin.released')}: ${money(report.data.totals.gross)} · ${tt('commission.admin.earned')}: ${money(report.data.totals.commission)} · ${tt('commission.returned')}: ${money(report.data.totals.rebated)}`}</Muted>
        </>
      ) : null}
      {heading(tt('commission.admin.reviews'))}
      {reviews.isSuccess && list.length === 0 ? <Muted>{tt('commission.admin.noReviews')}</Muted> : null}
      {list.map((r) => <ReviewCard key={r.id} r={r} />)}
      {audit.data?.problems ? (
        <>
          {heading(tt('commission.admin.audit'))}
          <Muted>{tt('commission.admin.auditSummary', { checked: audit.data.checked, faults: audit.data.faults })}</Muted>
          {audit.data.problems.map((f) => (
            <Card key={`${f.kind}:${f.reference}`}>
              <Text style={{ color: th.text }}>{`${tt(`commission.admin.severity.${f.severity}`)} · ${tt(`commission.admin.kind.${f.kind}`)}`}</Text>
              <Muted>{`${f.business_name} · ${f.reference} · ${tt('commission.admin.expected', { expected: f.expected, actual: f.actual })}`}</Muted>
            </Card>
          ))}
        </>
      ) : null}
    </ScrollView>
  );
}
