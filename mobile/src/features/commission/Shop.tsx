import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Share, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Card, Chip, ErrorBanner, Heading, Loading, Muted, TextField, useTheme } from '@/ui';
import { month, rate } from './model';

const REASONS = ['own_customer', 'walk_in', 'repeat_customer', 'other'] as const;

function useTt() {
  const { t, locale } = useI18n();
  return { tt: t as unknown as T, locale };
}

/** The terms and, for the owner, the button that accepts exactly what is shown. */
export function CommissionTerms({ businessId }: { businessId: string }) {
  const { tt, locale } = useTt();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId };
  const query = useQuery({
    queryKey: ['commission', 'terms', businessId],
    retry: false,
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/commission', { params: { path } })),
  });
  const accept = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/commission/accept', { params: { path }, body: { version: query.data!.version, rate_bps: query.data!.rate_bps } })),
    onSuccess: () => Promise.all([qc.invalidateQueries({ queryKey: ['commission'] }), qc.invalidateQueries({ queryKey: ['deposits'] })]),
  });
  const v = query.data;
  if (!v?.enabled) return null;
  return (
    <Card testID="commission-terms">
      <View style={{ gap: 8 }}>
        <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{tt('commission.title')}</Text>
        <Muted>{tt('commission.terms', { rate: rate(v.rate_bps) })}</Muted>
        {accept.error ? <ErrorBanner error={accept.error} /> : null}
        {v.accepted && v.accepted_at ? <Muted>{tt('commission.accepted', { date: new Date(v.accepted_at).toLocaleDateString(locale) })}</Muted> : null}
        {v.can_accept ? <Button testID="accept-terms" title={tt('commission.accept', { rate: rate(v.rate_bps) })} loading={accept.isPending} onPress={() => accept.mutate()} /> : null}
        {!v.accepted && !v.can_accept ? <Muted>{tt('commission.ownerOnly')}</Muted> : null}
      </View>
    </Card>
  );
}

/** On one repair: was commission taken, and "this was my own customer". */
export function TicketCommission({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const { tt } = useTt();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId, ticket_id: ticketId };
  const key = ['commission', 'ticket', ticketId];
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<(typeof REASONS)[number]>('own_customer');
  const [note, setNote] = useState('');
  const query = useQuery({
    queryKey: key,
    retry: false, // technicians and cashiers may not see money
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/tickets/{ticket_id}/commission', { params: { path } })),
  });
  const send = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/commission/challenge', { params: { path }, body: { reason, note: note.trim() } })),
    onSuccess: (data) => {
      qc.setQueryData(key, data);
      setOpen(false);
      setNote('');
    },
  });
  const v = query.data;
  if (!v || (!v.rate_bps && !v.charged && !v.review && !v.can_challenge)) return null;
  return (
    <View style={{ gap: 8 }}>
      <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{tt('commission.title')}</Text>
      <Muted>{v.rate_bps ? tt('commission.rateLine', { rate: rate(v.rate_bps) }) : tt('commission.none')}</Muted>
      {v.charged ? <Muted>{tt('commission.taken', { amount: money(v.charged) })}</Muted> : null}
      {v.review ? <Text style={{ color: th.text }} accessibilityLiveRegion="polite">{tt(`commission.status.${v.review.status}`)}</Text> : null}
      {v.review?.decision_note ? <Muted>{v.review.decision_note}</Muted> : null}
      {v.terms_required ? <CommissionTerms businessId={businessId} /> : null}
      {v.can_challenge && !open ? <Button testID="challenge" variant="ghost" title={tt('commission.challenge')} onPress={() => setOpen(true)} /> : null}
      {v.can_challenge && open ? (
        <Card>
          <View style={{ gap: 8 }}>
            <Muted>{tt('commission.challengeHelp')}</Muted>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {REASONS.map((r) => <Chip key={r} label={tt(`commission.reason.${r}`)} selected={r === reason} onPress={() => setReason(r)} />)}
            </View>
            <TextField label={tt('commission.note')} value={note} onChangeText={setNote} maxLength={300} multiline />
            {send.error ? <ErrorBanner error={send.error} /> : null}
            <Button testID="send-challenge" title={tt('commission.send')} disabled={note.trim().length < 10} loading={send.isPending} onPress={() => send.mutate()} />
          </View>
        </Card>
      ) : null}
    </View>
  );
}

export function PayoutsScreen({ businessId }: { businessId: string }) {
  const { tt, locale } = useTt();
  const th = useTheme();
  const auth = useAuthManager();
  const [back, setBack] = useState(0);
  const chosen = month(back);
  const params = { path: { business_id: businessId }, query: { month: chosen } };
  const report = useQuery({
    queryKey: ['commission', 'payouts', businessId, chosen],
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/payouts', { params })),
  });
  const share = useMutation({
    mutationFn: async () => {
      const out = await call(auth.client.GET('/v1/businesses/{business_id}/payouts/export', { params }));
      await Share.share({ message: out.csv, title: out.filename });
    },
  });
  const v = report.data;
  const totals = v
    ? ([['gross', v.totals.gross], ['commission', v.totals.commission], ['returned', v.totals.rebated], ['net', v.totals.net], ['refunded', v.totals.refunded]] as const)
    : [];
  const error = report.error ?? share.error;
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{tt('commission.payouts')}</Heading>
      <CommissionTerms businessId={businessId} />
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {[0, 1, 2, 3, 4, 5].map((n) => <Chip key={n} label={month(n)} selected={n === back} onPress={() => setBack(n)} />)}
      </View>
      {report.isPending ? <Loading /> : null}
      {error ? <ErrorBanner error={error} /> : null}
      {v ? (
        <>
          <Card testID="payout-totals">
            <View style={{ gap: 4 }}>
              {totals.map(([label, amount]) => (
                <View key={label} accessible style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 12, paddingVertical: 8, borderTopWidth: label === 'net' ? 2 : 0, borderTopColor: th.border }}>
                  <Text style={{ color: th.textMuted, flexShrink: 1 }}>{tt(`commission.${label}`)}</Text>
                  <Text style={{ color: th.text, fontWeight: '700', fontSize: label === 'net' ? 22 : 16 }}>{money(amount)}</Text>
                </View>
              ))}
            </View>
          </Card>
          {v.lines.length === 0 ? <Muted>{tt('commission.noLines')}</Muted> : null}
          {v.lines.map((l) => (
            <Card key={l.reference}>
              <View style={{ gap: 2 }}>
                <Text style={{ color: th.text, fontWeight: '700' }}>{`${tt(`commission.${l.kind}`)} · ${money(l.kind === 'release' ? l.net : l.amount)}`}</Text>
                <Muted>{`${new Date(l.at).toLocaleDateString(locale)} · ${l.deposit_reference}`}</Muted>
                {l.commission ? <Muted>{`${money(l.amount)} − ${money(l.commission)} (${rate(l.rate_bps)})`}</Muted> : null}
              </View>
            </Card>
          ))}
          <Button testID="share-csv" variant="secondary" title={tt('commission.share')} loading={share.isPending} onPress={() => share.mutate()} />
          <Muted>{tt('commission.notInvoice')}</Muted>
        </>
      ) : null}
    </ScrollView>
  );
}
