import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { OpenChatButton } from '@/features/conversations/OpenChatButton';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, ErrorBanner, Heading, Muted, useTheme } from '@/ui';
import { Advisor } from '@/features/advisor/Advisor';
import { Recommendation } from './Recommendation';
import { duration, FACTORS, isOpenQuote, money, newKey, type CustomerQuote } from './model';

/** The factors of every quote side by side. There is deliberately no combined score. */
function QuoteCard({ q, busy, onApprove, onDecline }: { q: CustomerQuote; busy: boolean; onApprove: () => void; onDecline: () => void }) {
  const { t } = useI18n();
  const th = useTheme();
  const [open, setOpen] = useState(false);
  const d = duration(q.turnaround_hours);
  return (
    <Card testID={`quote-${q.id}`}>
      <View style={{ gap: 6 }}>
        <Text style={{ color: th.text, fontSize: 18, fontWeight: '700' }}>{q.shop.name}</Text>
        <Text style={{ color: th.text, fontSize: 22, fontWeight: '800' }}>{money(q.total_amount, q.currency)}</Text>
        <Muted>{`${q.shop.distance_m != null ? `${t('quotes.away', { km: (q.shop.distance_m / 1000).toFixed(1) })} · ` : ''}${t('quotes.approvedQuotes', { count: q.shop.approved_quotes_12m })}`}</Muted>
        {q.badges.length > 0 ? <Text style={{ color: th.primary, fontWeight: '700' }}>{FACTORS.filter((f) => q.badges.includes(f)).map((f) => t(`quotes.badges.${f}`)).join(' · ')}</Text> : null}
        <Text style={{ color: th.text }}>{`${t('quotes.parts')}: ${q.part_quality ? t(`quotes.grades.${q.part_quality.grade}`) : t('quotes.noParts')}`}</Text>
        <Text style={{ color: th.text }}>{`${t('quotes.ready')}: ${d.unit === 'hours' ? t('quotes.hours', { hours: d.n }) : t('quotes.days', { days: d.n })}`}</Text>
        <Text style={{ color: th.text }}>{`${t('quotes.warranty')}: ${q.warranty_days === 0 ? t('quotes.noWarranty') : t('quotes.warrantyDays', { days: q.warranty_days })}`}</Text>
        <Button title={t('quotes.lines')} variant="secondary" onPress={() => setOpen(!open)} />
        {open ? (
          <View style={{ gap: 4 }}>
            {q.lines.map((l) => <Text key={l.id} style={{ color: th.text }}>{`${l.quantity > 1 ? `${l.quantity} × ` : ''}${l.description}${l.part_grade ? ` (${t(`quotes.grades.${l.part_grade}`)})` : ''} — ${money(l.amount, q.currency)}`}</Text>)}
            {q.note ? <Muted>{`${t('quotes.note')}: ${q.note}`}</Muted> : null}
          </View>
        ) : null}
        <OpenChatButton side={{}} requestId={q.request_id} businessId={q.shop.business_id} title={t('quotes.askQuestion')} testID={`ask-${q.id}`} />
        {q.status === 'approved' ? (
          <View>
            <Text style={{ color: th.success, fontWeight: '700' }}>{t('quotes.approved')}</Text>
            <Muted>{t('quotes.approvedHelp')}</Muted>
            {q.snapshot ? <Muted>{`${t('quotes.proof')}: ${q.snapshot.sha256.slice(0, 16)}…`}</Muted> : null}
          </View>
        ) : isOpenQuote(q) ? (
          <View style={{ gap: 8 }}>
            {q.valid_until ? <Muted>{t('quotes.validUntil', { date: new Date(q.valid_until).toLocaleDateString() })}</Muted> : null}
            <Button title={t('quotes.approve')} loading={busy} onPress={onApprove} testID={`approve-${q.id}`} />
            <Button title={t('quotes.decline')} variant="secondary" disabled={busy} onPress={onDecline} />
          </View>
        ) : <Muted>{t(`quotes.status.${q.status}`)}</Muted>}
      </View>
    </Card>
  );
}

export function CompareSection({ requestId, enabled }: { requestId: string; enabled: boolean }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [confirm, setConfirm] = useState<CustomerQuote | null>(null);
  const [advising, setAdvising] = useState(false);
  const attempts = useRef(new Map<string, string>());
  const key = ['quotes', requestId, locale];
  const list = useQuery({
    queryKey: key,
    enabled,
    refetchInterval: 20_000,
    queryFn: () => call(auth.client.GET('/v1/me/requests/{request_id}/quotes', { params: { path: { request_id: requestId }, query: { lang: locale } } })),
  });
  const decide = useMutation({
    mutationFn: ({ q, action }: { q: CustomerQuote; action: 'approve' | 'decline' }) => {
      const k = `${q.id}:${action}`;
      if (!attempts.current.has(k)) attempts.current.set(k, newKey());
      const params = { path: { quote_id: q.id }, header: { 'Idempotency-Key': attempts.current.get(k) as string, 'If-Match': q.etag }, query: { lang: locale } };
      return call(action === 'approve' ? auth.client.POST('/v1/quotes/{quote_id}/approve', { params }) : auth.client.POST('/v1/quotes/{quote_id}/decline', { params }));
    },
    onSuccess: (data) => {
      qc.setQueryData(key, data);
      void qc.invalidateQueries({ queryKey: ['my-request', requestId] });
      void qc.invalidateQueries({ queryKey: ['my-requests'] });
      setConfirm(null);
    },
    onError: () => void qc.invalidateQueries({ queryKey: key }),
  });
  const quotes = list.data?.quotes ?? [];
  if (!enabled) return null;
  if (list.isSuccess && quotes.length === 0) return <Muted>{t('quotes.none')}</Muted>;
  return (
    <View style={{ gap: 12 }}>
      <Heading>{t('quotes.compareTitle')}</Heading>
      <Muted>{t('quotes.factorsHint')}</Muted>
      {quotes.filter(isOpenQuote).length > 1 && !quotes.some((q) => q.status === 'approved') ? (
        <Recommendation requestId={requestId} shops={Object.fromEntries(quotes.filter(isOpenQuote).map((q) => [q.id, q.shop.name]))} />
      ) : null}
      {quotes.map((q) => (
        <QuoteCard key={q.id} q={q} busy={decide.isPending && decide.variables?.q.id === q.id} onApprove={() => setConfirm(q)} onDecline={() => decide.mutate({ q, action: 'decline' })} />
      ))}
      {quotes.some(isOpenQuote) ? <Button title={t('advisor.open')} variant="ghost" onPress={() => setAdvising(!advising)} testID="open-advisor" /> : null}
      {advising && quotes.some(isOpenQuote) ? <Advisor repairCost={Math.min(...quotes.filter(isOpenQuote).map((q) => q.total_amount))} /> : null}
      {confirm ? (
        <Banner kind="info">
          <View style={{ gap: 8 }}>
            <Text>{t('quotes.approveConfirm', { shop: confirm.shop.name, amount: money(confirm.total_amount, confirm.currency) })}</Text>
            <Button title={t('quotes.approve')} loading={decide.isPending} onPress={() => decide.mutate({ q: confirm, action: 'approve' })} testID="confirm-approve" />
            <Button title={t('common.cancel')} variant="secondary" onPress={() => setConfirm(null)} />
          </View>
        </Banner>
      ) : null}
      {decide.isError ? <ErrorBanner error={decide.error} onReload={() => { decide.reset(); void qc.invalidateQueries({ queryKey: key }); }} /> : null}
    </View>
  );
}
