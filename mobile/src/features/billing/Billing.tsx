import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { ScrollView, Share, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useFlags } from '@/lib/client-config';
import { useI18n } from '@/lib/i18n';
import { OnlinePay, inFlight } from './OnlinePay';
import { Banner, Button, Card, Chip, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';
import { useRouter } from 'expo-router';
import { push } from '@/lib/nav';
import { DepositStatement } from '@/features/deposits/Deposits';

type BillingView = components['schemas']['BillingOut'];
const day = (iso: string) => new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(iso));
const newKey = () => `m-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;

/** A shop's plan, guarantee and invoices. Paying from inside the app is behind a server flag that is
 * off by default: app stores restrict selling subscriptions outside their own billing (ADR-0032). */
export function BillingScreen({ businessId }: { businessId: string }) {
  const router = useRouter();
  const { t } = useI18n();
  const tt = t as unknown as T;
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const canPay = useFlags().billingPay;
  const path = { business_id: businessId };
  const key = ['biz', businessId, 'billing'];
  const [txn, setTxn] = useState('');
  const [months, setMonths] = useState<1 | 3 | 12>(1);
  const intent = useRef({ for: '', key: '' });
  const keyFor = (what: string) => {
    if (intent.current.for !== what) intent.current = { for: what, key: newKey() };
    return intent.current.key;
  };

  const view = useQuery({ queryKey: key, queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/subscription', { params: { path } })) });
  const shop = useQuery({ queryKey: ['biz', businessId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}', { params: { path } })) });
  const plans = useQuery({ enabled: canPay, queryKey: ['plans'], queryFn: () => call(auth.client.GET('/v1/plans')) });
  const act = useMutation({
    mutationFn: (run: () => Promise<BillingView>) => run(),
    onSuccess: (data) => {
      qc.setQueryData(key, data);
      setTxn('');
      intent.current = { for: '', key: '' };
    },
  });
  const owner = shop.data?.my_role === 'owner';
  const b = view.data;
  const open = b?.open_invoice;
  const sub = b?.subscription;
  // The newest attempt on the open invoice decides what the owner sees.
  const attempt = open ? b?.payments?.find((p) => p.invoice_id === open.id) : undefined;
  const asking = inFlight(attempt);
  // Money we hold but have not applied: say so, and do not invite a second payment.
  const held = attempt?.status === 'review' && !attempt.resolution;

  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('billing.title')}</Heading>
      {view.isPending ? <Loading /> : null}
      {view.isError ? <RetryBlock error={view.error} hasCache={!!b} onRetry={() => void view.refetch()} /> : null}
      {act.error ? <ErrorBanner error={act.error} /> : null}
      {b ? (
        <>
          <Text style={{ color: th.text, fontWeight: '700' }}>{tt('billing.current', { plan: tt(`billing.plan.${b.plan_code}`) })}</Text>
          {b.pilot_ends_at ? <Banner>{tt('billing.pilotEnds', { date: day(b.pilot_ends_at) })}</Banner> : null}
          {sub?.status === 'active' ? <Muted>{tt(sub.cancel_at_period_end ? 'billing.willEnd' : 'billing.until', { date: day(sub.period_end) })}</Muted> : null}
          {sub?.status === 'past_due' ? <Banner kind="error">{t('billing.pastDue')}</Banner> : null}
          {sub?.status === 'ended' ? <Banner>{t('billing.ended')}</Banner> : null}
          <Card testID="proof">
            <View style={{ gap: 4 }}>
              <Text style={{ color: th.text, fontWeight: '700' }}>{t('billing.proofTitle')}</Text>
              <Muted>{b.proof.unlocked ? tt('billing.proofDone', { count: b.proof.enquiries }) : tt('billing.proofWaiting', { count: b.proof.enquiries, needed: b.proof.needed })}</Muted>
              <Muted>{tt('billing.proofPromise', { target: b.proof.monthly_target })}</Muted>
            </View>
          </Card>
          {!canPay ? <Muted>{t('billing.mobileWeb')}</Muted> : null}
          {open ? (
            <Card testID="open-invoice">
              <View style={{ gap: 8 }}>
                <Text style={{ color: th.text, fontWeight: '700', fontSize: 20 }}>{`${tt('billing.invoice', { ref: open.reference })} · ${money(open.amount)}`}</Text>
                {open.reject_reason ? <Banner kind="error">{tt(`billing.reason.${open.reject_reason}`)}</Banner> : null}
                {open.status === 'submitted' ? <Muted>{t('billing.waiting')}</Muted> : null}
                {held ? <Banner>{t('billing.online.review')}</Banner> : null}
                {open.status === 'open' && canPay && owner && b.online_payment && !held ? <OnlinePay key={open.id} businessId={businessId} invoice={open} attempt={attempt} newKey={newKey} /> : null}
                {open.status === 'open' && canPay && !asking && !held ? (
                  <>
                    {b.online_payment ? <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{t('billing.online.byHand')}</Text> : null}
                    <Muted>{b.pay_to.momo_pay_code ? tt('billing.payHow', { amount: money(open.amount), code: b.pay_to.momo_pay_code, name: b.pay_to.account_name, ref: open.reference }) : t('billing.payContact')}</Muted>
                    {owner ? (
                      <>
                        <TextField label={t('billing.txnLabel')} value={txn} onChangeText={setTxn} maxLength={60} autoCapitalize="characters" autoCorrect={false} />
                        <Button title={t('billing.sendTxn')} testID="send-txn" loading={act.isPending} disabled={txn.trim().length < 6} onPress={() => act.mutate(() => call(auth.client.POST('/v1/businesses/{business_id}/invoices/{invoice_id}/payment', { params: { path: { ...path, invoice_id: open.id }, header: { 'Idempotency-Key': keyFor(`p:${open.id}:${txn}`) } }, body: { momo_txn_id: txn } })))} />
                        <Button title={t('billing.cancelInvoice')} variant="ghost" onPress={() => act.mutate(() => call(auth.client.POST('/v1/businesses/{business_id}/invoices/{invoice_id}/cancel', { params: { path: { ...path, invoice_id: open.id } } })))} />
                      </>
                    ) : <Muted>{t('billing.ownerOnly')}</Muted>}
                  </>
                ) : null}
              </View>
            </Card>
          ) : canPay && owner && b.proof.unlocked ? (
            <View style={{ gap: 8 }}>
              <View style={{ flexDirection: 'row', gap: 8 }}>
                {([1, 3, 12] as const).map((n) => <Chip key={n} label={tt(`billing.months${n}`)} selected={months === n} onPress={() => setMonths(n)} />)}
              </View>
              {(plans.data ?? []).filter((p) => p.price > 0).map((p) => (
                <Button key={p.code} testID={`buy-${p.code}`} loading={act.isPending} title={`${t('billing.choose')}: ${tt(`billing.plan.${p.code}`)} · ${money(p.price * months)}`} onPress={() => act.mutate(() => call(auth.client.POST('/v1/businesses/{business_id}/invoices', { params: { path, header: { 'Idempotency-Key': keyFor(`i:${p.code}:${months}`) } }, body: { plan_code: p.code, months } })))} />
              ))}
            </View>
          ) : null}
          {owner && sub && sub.status !== 'ended' ? (
            <Button variant="secondary" title={t(sub.cancel_at_period_end ? 'billing.resumeRenewal' : 'billing.stopRenewal')} onPress={() => act.mutate(() => call(auth.client.PUT('/v1/businesses/{business_id}/subscription/cancellation', { params: { path }, body: { cancel: !sub.cancel_at_period_end } })))} />
          ) : null}
          {b.guarantee_months.length ? <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{t('billing.months')}</Text> : null}
          {b.guarantee_months.map((w) => <Muted key={w.starts_at}>{`${day(w.starts_at)} – ${day(w.ends_at)}: ${tt(`billing.window.${w.status}`)}`}</Muted>)}
          <Text accessibilityRole="header" style={{ color: th.text, fontWeight: '700' }}>{t('billing.history')}</Text>
          {b.invoices.length === 0 ? <Muted>{t('billing.none')}</Muted> : null}
          {b.invoices.map((i) => (
            <View key={i.id} style={{ gap: 4 }}>
              <Muted>{`${i.reference} · ${day(i.created_at)} · ${money(i.amount)} · ${tt(`billing.status.${i.status}`)}`}</Muted>
              {i.status === 'paid' && i.paid_at ? (
                <Button
                  variant="ghost"
                  testID={`receipt-${i.id}`}
                  title={`${t('billing.online.receipt')} ${i.reference}`}
                  onPress={() => void Share.share({ message: [
                    t('billing.receipt.title'),
                    `${t('billing.receipt.shop')}: ${shop.data?.name ?? ''}`,
                    `${t('billing.receipt.invoice')}: ${i.reference}`,
                    `${t('billing.receipt.plan')}: ${tt(`billing.plan.${i.plan_code}`)}`,
                    `${t('billing.receipt.months')}: ${i.months}`,
                    `${t('billing.receipt.amount')}: ${money(i.amount)}`,
                    `${t('billing.receipt.paidOn')}: ${day(i.paid_at!)}`,
                    `${t('billing.receipt.method')}: ${t(i.paid_via === 'online' ? 'billing.receipt.online' : 'billing.receipt.manual')}`,
                  ].join('\n') })}
                />
              ) : null}
            </View>
          ))}
        </>
      ) : null}
      <DepositStatement businessId={businessId} />
      <Button testID="open-payouts" variant="secondary" title={tt('commission.payouts')} onPress={() => push(router, `/biz/${businessId}/payouts`)} />
    </ScrollView>
  );
}
