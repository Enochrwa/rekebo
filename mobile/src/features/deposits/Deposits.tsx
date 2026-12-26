import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { cut, rate } from '@/features/commission/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, Chip, ErrorBanner, Muted, TextField, useTheme } from '@/ui';

type Deposit = components['schemas']['DepositOut'];
type Milestone = Deposit['milestone'];

const BUSY: Deposit['state'][] = ['paying', 'releasing', 'refunding'];
const newKey = () => `m-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
const digits = (v: string) => v.replace(/\D/g, '');

/** One key per distinct action, kept until it succeeds, so a retry never moves money twice. */
function useKeys() {
  const keys = useRef(new Map<string, string>());
  return {
    key: (what: string) => keys.current.get(what) ?? keys.current.set(what, newKey()).get(what)!,
    done: (what: string) => keys.current.delete(what),
  };
}

function useTt() {
  const { t, locale } = useI18n();
  return { tt: t as unknown as T, locale };
}

export function DepositSummary({ d }: { d: Deposit }) {
  const { tt } = useTt();
  const th = useTheme();
  return (
    <View style={{ gap: 2 }}>
      <Text style={{ color: th.text, fontWeight: '700' }}>{`${tt(`deposits.milestone.${d.milestone}`)} · ${money(d.amount)}`}</Text>
      <Text style={{ color: th.text }} accessibilityLiveRegion="polite">{tt(`deposits.state.${d.state}`)}</Text>
      {d.note ? <Muted>{d.note}</Muted> : null}
      {d.held > 0 && d.held !== d.amount ? <Muted>{tt('deposits.stillHeld', { amount: money(d.held) })}</Muted> : null}
      {d.released_amount > 0 ? <Muted>{tt('deposits.toShop', { amount: money(d.released_amount) })}</Muted> : null}
      {d.refunded_amount > 0 ? <Muted>{tt('deposits.returned', { amount: money(d.refunded_amount) })}</Muted> : null}
      {d.commission_charged ? <Muted>{tt('commission.taken', { amount: money(d.commission_charged) })}</Muted> : null}
      <Muted>{d.reference}</Muted>
    </View>
  );
}

function CustomerDeposit({ d, refresh }: { d: Deposit; refresh: () => Promise<unknown> }) {
  const { tt, locale } = useTt();
  const auth = useAuthManager();
  const keys = useKeys();
  const [phone, setPhone] = useState('');
  const [sure, setSure] = useState(false);
  const path = { deposit_id: d.id };
  const act = useMutation({
    mutationFn: async (action: 'pay' | 'release') => {
      const what = `${action}:${d.id}:${action === 'pay' ? phone.trim() : ''}`;
      const params = { path, header: { 'Idempotency-Key': keys.key(what) } };
      if (action === 'pay') await call(auth.client.POST('/v1/me/deposits/{deposit_id}/pay', { params, body: { phone: phone.trim() || null } }));
      else await call(auth.client.POST('/v1/me/deposits/{deposit_id}/release', { params }));
      keys.done(what);
    },
    onSuccess: async () => {
      setSure(false);
      await refresh();
    },
  });
  const check = useQuery({
    queryKey: ['deposit', d.id, 'check'],
    enabled: d.state === 'paying',
    refetchInterval: 4000,
    queryFn: async () => {
      const now = await call(auth.client.POST('/v1/me/deposits/{deposit_id}/check', { params: { path } }));
      if (now.state !== 'paying') await refresh();
      return now;
    },
  });
  const error = act.error ?? check.error;
  return (
    <Card testID={`deposit-${d.id}`}>
      <View style={{ gap: 8 }}>
        <DepositSummary d={d} />
        {error ? <ErrorBanner error={error} /> : null}
        {d.failure_code ? <Banner kind="error">{tt(`deposits.failed.${d.failure_code}`)}</Banner> : null}
        {d.state === 'paying' ? <Button variant="secondary" title={tt('deposits.checkNow')} loading={check.isFetching} onPress={() => void check.refetch()} /> : null}
        {d.can_pay ? (
          <>
            <TextField label={tt('deposits.phone')} value={phone} onChangeText={setPhone} keyboardType="phone-pad" autoComplete="tel" maxLength={32} />
            <Button testID="pay-deposit" title={tt('deposits.pay', { amount: money(d.amount) })} loading={act.isPending} onPress={() => act.mutate('pay')} />
          </>
        ) : null}
        {d.state === 'held' && d.release_due_at ? <Muted>{tt('deposits.releaseAt', { date: new Date(d.release_due_at).toLocaleString(locale) })}</Muted> : null}
        {d.can_release ? (
          sure ? (
            <>
              <Muted>{tt('deposits.releaseSure', { amount: money(d.held) })}</Muted>
              <Button title={tt('deposits.confirmRelease')} loading={act.isPending} onPress={() => act.mutate('release')} />
            </>
          ) : (
            <Button variant="secondary" title={tt('deposits.release')} onPress={() => setSure(true)} />
          )
        ) : null}
      </View>
    </Card>
  );
}

export function CustomerDeposits({ ticketId }: { ticketId: string }) {
  const { tt } = useTt();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const key = ['deposits', 'mine', ticketId];
  const query = useQuery({
    queryKey: key,
    refetchInterval: (q) => (q.state.data?.items?.some((d) => BUSY.includes(d.state)) ? 5000 : 30_000),
    queryFn: () => call(auth.client.GET('/v1/me/tickets/{ticket_id}/deposits', { params: { path: { ticket_id: ticketId } } })),
  });
  if (query.error) return <ErrorBanner error={query.error} />;
  const items = query.data?.items?.filter((d) => d.state !== 'cancelled') ?? [];
  if (!items.length) return null;
  return (
    <View style={{ gap: 8 }}>
      <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{tt('deposits.title')}</Text>
      <Muted>{tt('deposits.explain')}</Muted>
      {items.map((d) => <CustomerDeposit key={d.id} d={d} refresh={() => qc.invalidateQueries({ queryKey: key })} />)}
    </View>
  );
}

function ShopDeposit({ businessId, d, refresh }: { businessId: string; d: Deposit; refresh: () => Promise<unknown> }) {
  const { tt } = useTt();
  const auth = useAuthManager();
  const keys = useKeys();
  const [amount, setAmount] = useState('');
  const path = { business_id: businessId, deposit_id: d.id };
  const act = useMutation({
    mutationFn: async (action: 'cancel' | 'refund') => {
      if (action === 'cancel') return void (await call(auth.client.POST('/v1/businesses/{business_id}/deposits/{deposit_id}/cancel', { params: { path } })));
      const what = `refund:${d.id}:${amount}`;
      await call(auth.client.POST('/v1/businesses/{business_id}/deposits/{deposit_id}/refund', { params: { path, header: { 'Idempotency-Key': keys.key(what) } }, body: { amount: amount ? Number(amount) : null } }));
      keys.done(what);
    },
    onSuccess: async () => {
      setAmount('');
      await refresh();
    },
  });
  return (
    <Card testID={`deposit-${d.id}`}>
      <View style={{ gap: 8 }}>
        <DepositSummary d={d} />
        {act.error ? <ErrorBanner error={act.error} /> : null}
        {d.can_cancel ? <Button variant="ghost" title={tt('deposits.cancel')} loading={act.isPending} onPress={() => act.mutate('cancel')} /> : null}
        {d.can_refund ? (
          <>
            <TextField label={tt('deposits.refundAmount')} value={amount} onChangeText={(v) => setAmount(digits(v))} keyboardType="number-pad" />
            <Button variant="secondary" title={tt('deposits.refund')} loading={act.isPending} onPress={() => act.mutate('refund')} />
          </>
        ) : null}
      </View>
    </Card>
  );
}

function AskForm({ businessId, ticketId, limits, bps, blocked, refresh }: { businessId: string; ticketId: string; limits: Record<Milestone, number>; bps: number; blocked: boolean; refresh: () => Promise<unknown> }) {
  const { tt } = useTt();
  const auth = useAuthManager();
  const keys = useKeys();
  const open = (['parts', 'completion'] as const).filter((m) => limits[m] > 0);
  const [chosen, setChosen] = useState<Milestone>('parts');
  const milestone = open.includes(chosen) ? chosen : open[0]!;
  const [amount, setAmount] = useState('');
  const [note, setNote] = useState('');
  const ask = useMutation({
    mutationFn: async () => {
      const what = `ask:${ticketId}:${milestone}:${amount}`;
      await call(auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/deposits', { params: { path: { business_id: businessId, ticket_id: ticketId }, header: { 'Idempotency-Key': keys.key(what) } }, body: { milestone, amount: Number(amount), note: note.trim() || null } }));
      keys.done(what);
    },
    onSuccess: async () => {
      setAmount('');
      setNote('');
      await refresh();
    },
  });
  return (
    <Card>
      <View style={{ gap: 8 }}>
        <Muted>{tt('deposits.request')}</Muted>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {open.map((m) => <Chip key={m} label={tt(`deposits.milestone.${m}`)} selected={m === milestone} onPress={() => setChosen(m)} />)}
        </View>
        <Muted>{tt('deposits.upTo', { amount: money(limits[milestone]) })}</Muted>
        <TextField label={tt('deposits.amount')} value={amount} onChangeText={(v) => setAmount(digits(v))} keyboardType="number-pad" />
        <TextField label={tt('deposits.note')} value={note} onChangeText={setNote} maxLength={140} />
        {bps && Number(amount) > 0 ? <Muted>{tt('commission.willTake', { rate: rate(bps), amount: money(cut(Number(amount), bps)) })}</Muted> : null}
        {ask.error ? <ErrorBanner error={ask.error} /> : null}
        <Button testID="ask-deposit" title={tt('deposits.send')} disabled={blocked || Number(amount) < 500 || Number(amount) > limits[milestone]} loading={ask.isPending} onPress={() => ask.mutate()} />
      </View>
    </Card>
  );
}

export function ShopTicketDeposits({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const { tt } = useTt();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const key = ['deposits', 'shop', ticketId];
  const query = useQuery({
    queryKey: key,
    retry: false, // technicians and cashiers may not see money
    refetchInterval: 20_000,
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/tickets/{ticket_id}/deposits', { params: { path: { business_id: businessId, ticket_id: ticketId } } })),
  });
  const v = query.data;
  if (!v?.items) return null;
  const canAsk = v.max_parts > 0 || v.max_completion > 0;
  if (!v.items.length && !canAsk) return null;
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  return (
    <View style={{ gap: 8 }}>
      <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{tt('deposits.title')}</Text>
      {v.items.map((d) => <ShopDeposit key={d.id} businessId={businessId} d={d} refresh={refresh} />)}
      {canAsk ? <AskForm businessId={businessId} ticketId={ticketId} limits={{ parts: v.max_parts, completion: v.max_completion }} bps={v.commission_bps ?? 0} blocked={!!v.commission_terms_required} refresh={refresh} /> : null}
    </View>
  );
}

export function DepositStatement({ businessId }: { businessId: string }) {
  const { tt } = useTt();
  const th = useTheme();
  const auth = useAuthManager();
  const query = useQuery({
    queryKey: ['deposits', 'statement', businessId],
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/deposits', { params: { path: { business_id: businessId } } })),
  });
  const v = query.data;
  if (!v?.items) return null;
  return (
    <View style={{ gap: 8 }}>
      <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{tt('deposits.statement')}</Text>
      <Muted>{`${tt('deposits.held')}: ${money(v.held_total)} · ${tt('deposits.releasedTotal')}: ${money(v.released_total)} · ${tt('deposits.refundedTotal')}: ${money(v.refunded_total)} · ${tt('commission.takenTotal')}: ${money(v.commission_total ?? 0)}`}</Muted>
      {v.items.length === 0 ? <Muted>{tt('deposits.none')}</Muted> : null}
      {v.items.map((d) => <Card key={d.id}><DepositSummary d={d} /></Card>)}
    </View>
  );
}
