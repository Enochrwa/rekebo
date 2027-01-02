import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { push } from '@/lib/nav';
import { Banner, Button, Card, Chip, EmptyState, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme, mendedCard } from '@/ui';
import {
  CUSTOMER_REASONS, CUSTOMER_WANTS, SHOP_REASONS, SHOP_WANTS, dayLabel, loose, timeLabel,
  type CaseAction, type CaseApi, type Dispute, type DisputeSummary,
} from './model';

const asDispute = (x: unknown): Dispute => x as Dispute;

function Evidence({ d }: { d: Dispute }) {
  const { t } = useI18n();
  const b = d.bundle;
  const [open, setOpen] = useState(false);
  return (
    <Card label={t('disputes.evidence.title')} onPress={() => setOpen(!open)} testID="evidence">
      <Text style={{ fontWeight: '700' }}>{t('disputes.evidence.title')}</Text>
      {open ? (
        <View style={{ gap: 4 }}>
          <Muted>{`${t('disputes.evidence.repair')}: ${b.shop_name} · ${b.item} · #${b.ticket_code}`}</Muted>
          <Muted>{`${t('disputes.evidence.total')}: ${money(b.total_amount, b.currency)}`}</Muted>
          <Muted>{`${t('disputes.evidence.warranty')}: ${t('disputes.evidence.days', { n: b.warranty_days })}`}</Muted>
          {b.evidence.map((e) => <Muted key={e.stage}>{t('disputes.evidence.photos', { count: e.count, stage: e.stage })}</Muted>)}
          {b.device_code ? <Muted>{t('disputes.evidence.device', { code: b.device_code })}</Muted> : null}
          <Muted>{`${t('disputes.evidence.fingerprint')}: ${b.sha256.slice(0, 16)}`}</Muted>
          <Muted>{t('disputes.evidence.frozen')}</Muted>
        </View>
      ) : null}
    </Card>
  );
}

/** One case, whoever is looking: only the buttons the API allows are shown. */
export function CaseScreen({ queryKey, api }: { queryKey: unknown[]; api: CaseApi }) {
  const { t } = useI18n();
  const th = useTheme();
  const qc = useQueryClient();
  const [text, setText] = useState('');
  const q = useQuery({ queryKey, queryFn: api.load, refetchInterval: 30_000 });
  const act = useMutation({
    mutationFn: (v: { action: CaseAction; body?: Record<string, unknown> }) => api.act(v.action, v.body),
    onSuccess: (data) => { qc.setQueryData(queryKey, data); setText(''); },
  });
  const d = q.data;
  if (q.isError) return <ScrollView contentContainerStyle={{ padding: 16 }}><RetryBlock error={q.error} hasCache={false} onRetry={() => void q.refetch()} /></ScrollView>;
  if (!d) return <Loading />;
  const closed = d.status === 'resolved' || d.status === 'withdrawn';
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      <Heading>{t('disputes.case', { code: d.public_code })}</Heading>
      <Muted>{`${t(`disputes.openedBy.${d.opened_by}`)} · ${t(`disputes.reasons.${d.reason}`)} · ${t(`disputes.wants.${d.wanted}`)}`}</Muted>
      <Text accessibilityLiveRegion="polite" style={{ color: th.text, fontWeight: '700' }}>{`${t(`disputes.status.${d.status}`)}${d.outcome ? ` · ${t(`disputes.outcome.${d.outcome}`)}` : ''}`}</Text>
      {!closed ? <Text style={{ color: d.overdue ? th.danger : th.text }}>{d.overdue ? t('disputes.overdue') : t('disputes.due', { date: dayLabel(d.due_at) })}</Text> : null}
      {d.needs_my_answer ? <Banner kind="info">{t('disputes.needsAnswer')}</Banner> : null}
      <Card><Text style={{ color: th.text }}>{d.description}</Text></Card>
      <Evidence d={d} />
      {d.proposal_outcome ? (
        <Card testID="proposal">
          <Text style={{ fontWeight: '700', color: th.text }}>{`${t('disputes.proposal.title')}: ${t(`disputes.outcome.${d.proposal_outcome}`)}`}</Text>
          <Text style={{ color: th.text }}>{d.proposal_note}</Text>
          {d.can_answer_proposal ? (
            <View style={{ gap: 8 }}>
              <Button title={t('disputes.proposal.accept')} loading={act.isPending} onPress={() => act.mutate({ action: 'proposal', body: { accept: true } })} testID="accept-proposal" />
              <Button title={t('disputes.proposal.decline')} variant="secondary" loading={act.isPending} onPress={() => act.mutate({ action: 'proposal', body: { accept: false } })} />
            </View>
          ) : d.status === 'proposed' ? <Muted>{t('disputes.proposal.waiting')}</Muted> : null}
        </Card>
      ) : null}
      {d.resolution_note && d.status === 'resolved' ? <Banner kind="success">{d.resolution_note}</Banner> : null}
      <View accessibilityLabel={t('disputes.timeline')} style={{ gap: 8 }}>
        {d.events.map((e) => (
          <View key={e.id} style={{ padding: 12, ...mendedCard, backgroundColor: th.card, borderWidth: e.mine ? 2 : 1, borderColor: e.mine ? th.primary : th.border }}>
            <Muted>{`${t(`disputes.actor.${e.actor_kind}`)} · ${t(`disputes.events.${e.kind}`)} · ${timeLabel(e.created_at)}`}</Muted>
            {e.body ? <Text style={{ color: th.text }}>{e.body}</Text> : null}
          </View>
        ))}
      </View>
      {d.can_respond || d.can_message ? (
        <View style={{ gap: 8 }}>
          <TextField label={d.can_respond ? t('disputes.respond.label') : t('disputes.message.label')} value={text} onChangeText={setText} multiline maxLength={1000} testID="case-text" />
          <Button title={t('disputes.send')} disabled={text.trim().length < 2} loading={act.isPending} onPress={() => act.mutate({ action: d.can_respond ? 'respond' : 'messages', body: { body: text.trim() } })} testID="case-send" />
        </View>
      ) : null}
      {d.can_request_mediation ? <Button title={t('disputes.mediation')} variant="secondary" loading={act.isPending} onPress={() => act.mutate({ action: 'mediation' })} /> : null}
      {d.can_withdraw ? <Button title={t('disputes.withdraw')} variant="secondary" loading={act.isPending} onPress={() => act.mutate({ action: 'withdraw' })} /> : null}
      {act.error ? <ErrorBanner error={act.error} /> : null}
    </ScrollView>
  );
}

function OpenForm({ side, open, onOpened }: { side: 'customer' | 'shop'; open: (b: { reason: string; wanted: string; description: string }) => Promise<Dispute>; onOpened: (d: Dispute) => void }) {
  const { t } = useI18n();
  const reasons = side === 'customer' ? CUSTOMER_REASONS : SHOP_REASONS;
  const wants = side === 'customer' ? CUSTOMER_WANTS : SHOP_WANTS;
  const [reason, setReason] = useState<string>(reasons[0]);
  const [wanted, setWanted] = useState<string>(wants[0]);
  const [description, setDescription] = useState('');
  const send = useMutation({ mutationFn: () => open({ reason, wanted, description: description.trim() }), onSuccess: onOpened });
  return (
    <View style={{ gap: 10 }}>
      <Muted>{t('disputes.intro')}</Muted>
      <Text accessibilityRole="header">{t('disputes.form.reason')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>{reasons.map((r) => <Chip key={r} label={t(`disputes.reasons.${r}`)} selected={reason === r} onPress={() => setReason(r)} />)}</View>
      <Text accessibilityRole="header">{t('disputes.form.wanted')}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>{wants.map((w) => <Chip key={w} label={t(`disputes.wants.${w}`)} selected={wanted === w} onPress={() => setWanted(w)} />)}</View>
      <TextField label={t('disputes.form.description')} hint={t('disputes.form.hint')} value={description} onChangeText={setDescription} multiline maxLength={800} testID="dispute-description" />
      <Button title={t('disputes.form.submit')} disabled={description.trim().length < 10} loading={send.isPending} onPress={() => send.mutate()} testID="dispute-submit" />
      {send.error ? <ErrorBanner error={send.error} /> : null}
    </View>
  );
}

/** Customer: on their repair, "Report a problem", then their case(s). */
export function CustomerDisputeSection({ ticketId }: { ticketId: string }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const [form, setForm] = useState(false);
  const key = ['ticket-disputes', ticketId];
  const list = useQuery({ queryKey: key, queryFn: () => call(loose(auth.client).GET('/v1/me/tickets/{ticket_id}/disputes', { params: { path: { ticket_id: ticketId } } }) as never) as Promise<DisputeSummary[]> });
  const items = Array.isArray(list.data) ? list.data : [];
  const hasOpen = items.some((d) => d.status === 'open' || d.status === 'in_mediation' || d.status === 'proposed');
  return (
    <View style={{ gap: 8 }}>
      <Text accessibilityRole="header" style={{ fontWeight: '700' }}>{t('disputes.title')}</Text>
      {items.map((d) => (
        <Card key={d.id} label={d.public_code} onPress={() => push(router, `/dispute?id=${d.id}`)} testID={`dispute-${d.id}`}>
          <Text style={{ fontWeight: '700' }}>{`#${d.public_code} · ${t(`disputes.status.${d.status}`)}${d.needs_my_answer ? ' ●' : ''}`}</Text>
        </Card>
      ))}
      {!hasOpen && !form ? <Button title={t('disputes.report')} variant="secondary" onPress={() => setForm(true)} testID="report-problem" /> : null}
      {form && !hasOpen ? (
        <OpenForm
          side="customer"
          open={async (body) => asDispute(await call(loose(auth.client).POST('/v1/me/tickets/{ticket_id}/dispute', { params: { path: { ticket_id: ticketId }, query: { lang: locale } }, body }) as never))}
          onOpened={(d) => { setForm(false); void qc.invalidateQueries({ queryKey: key }); push(router, `/dispute?id=${d.id}`); }}
        />
      ) : null}
    </View>
  );
}

export function MyDisputeScreen({ id }: { id: string }) {
  const auth = useAuthManager();
  const params = { path: { dispute_id: id } };
  const api: CaseApi = {
    load: async () => asDispute(await call(loose(auth.client).GET('/v1/me/disputes/{dispute_id}', { params }) as never)),
    act: async (action, body) => asDispute(await call(loose(auth.client).POST(`/v1/me/disputes/{dispute_id}/${action}`, { params, ...(body ? { body } : {}) }) as never)),
  };
  return <CaseScreen queryKey={['dispute', id]} api={api} />;
}

export function ShopDisputeScreen({ businessId, id }: { businessId: string; id: string }) {
  const auth = useAuthManager();
  const params = { path: { business_id: businessId, dispute_id: id } };
  const base = '/v1/businesses/{business_id}/disputes/{dispute_id}';
  const api: CaseApi = {
    load: async () => asDispute(await call(loose(auth.client).GET(base, { params }) as never)),
    act: async (action, body) => asDispute(await call(loose(auth.client).POST(`${base}/${action}`, { params, ...(body ? { body } : {}) }) as never)),
  };
  return <CaseScreen queryKey={['biz', businessId, 'dispute', id]} api={api} />;
}

export function ShopDisputesScreen({ businessId }: { businessId: string }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const router = useRouter();
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'disputes'],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => call(loose(auth.client).GET('/v1/businesses/{business_id}/disputes', { params: { path: { business_id: businessId }, query: pageParam ? { cursor: pageParam } : {} } }) as never) as Promise<{ items: DisputeSummary[]; next_cursor: string | null }>,
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Heading>{t('disputes.shop.title')}</Heading>
      <Muted>{t('disputes.shop.hint')}</Muted>
      {list.isPending ? <Loading /> : null}
      {list.isError ? <RetryBlock error={list.error} hasCache={!!list.data} onRetry={() => void list.refetch()} /> : null}
      {list.isSuccess && items.length === 0 ? <EmptyState title={t('disputes.none')} /> : null}
      {items.map((d) => (
        <Card key={d.id} label={d.public_code} onPress={() => push(router, `/biz/${businessId}/dispute?did=${d.id}`)} testID={`dispute-${d.id}`}>
          <Text style={{ fontWeight: '700' }}>{`#${d.public_code} · ${d.item}${d.needs_my_answer ? ' ●' : ''}`}</Text>
          <Muted>{`${t(`disputes.reasons.${d.reason}`)} · ${t(`disputes.status.${d.status}`)} · ${dayLabel(d.created_at)}`}</Muted>
        </Card>
      ))}
      {list.hasNextPage ? <Button title={t('disputes.more')} variant="secondary" onPress={() => void list.fetchNextPage()} /> : null}
    </ScrollView>
  );
}

/** Shop: on one repair that is ready or collected, open a case (for example a customer who never collects). */
export function ShopOpenDispute({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const router = useRouter();
  const [show, setShow] = useState(false);
  if (!show) return <Button title={t('disputes.shop.open')} variant="secondary" onPress={() => setShow(true)} testID="shop-open-dispute" />;
  return (
    <OpenForm
      side="shop"
      open={async (body) => asDispute(await call(loose(auth.client).POST('/v1/businesses/{business_id}/tickets/{ticket_id}/dispute', { params: { path: { business_id: businessId, ticket_id: ticketId }, query: { lang: locale } }, body }) as never))}
      onOpened={(d) => push(router, `/biz/${businessId}/dispute?did=${d.id}`)}
    />
  );
}
