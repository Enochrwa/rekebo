import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { money } from '@/features/quotes/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { CustomerDisputeSection } from '@/features/disputes/DisputeScreens';
import { Banner, Button, Card, Chip, ErrorBanner, Heading, Muted, TextField, useTheme } from '@/ui';
import { REPORT_REASONS, openWarranty } from './model';
import { ProgressBar } from './ProgressBar';
import { CustomerDeposits } from '@/features/deposits/Deposits';

type Lang = 'rw' | 'en' | 'fr';

export function Stars({ value, onChange }: { value: number; onChange?: (n: number) => void }) {
  const { t } = useI18n();
  const th = useTheme();
  return (
    <View style={{ flexDirection: 'row', gap: 4 }}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Pressable key={n} disabled={!onChange} onPress={() => onChange?.(n)} accessibilityRole="button" accessibilityLabel={t('reviews.stars', { n })} accessibilityState={{ selected: n <= value }} style={{ minHeight: 44, minWidth: 44, alignItems: 'center', justifyContent: 'center' }} testID={`star-${n}`}>
          <Text style={{ fontSize: 28, color: n <= value ? th.primary : th.border }}>{n <= value ? '★' : '☆'}</Text>
        </Pressable>
      ))}
    </View>
  );
}

/** The customer's view of their repair: status, shop photos, collection, warranty, review. Renders nothing before approval. */
export function TicketSection({ requestId, enabled }: { requestId: string; enabled: boolean }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [cancelling, setCancelling] = useState(false);
  const [rating, setRating] = useState(0);
  const [body, setBody] = useState('');
  const [reporting, setReporting] = useState(false);
  const key = ['my-ticket', requestId, locale];
  const q = useQuery({
    queryKey: key,
    enabled,
    retry: false,
    queryFn: () => call(auth.client.GET('/v1/me/requests/{request_id}/ticket', { params: { path: { request_id: requestId }, query: { lang: locale as Lang } } })),
    refetchInterval: (s) => (s.state.data && s.state.data.status !== 'collected' && s.state.data.status !== 'cancelled' ? 30_000 : false),
  });
  const x = q.data;
  const path = { ticket_id: x?.id ?? '' };
  const done = (d: unknown) => { qc.setQueryData(key, d); };
  const confirm = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/me/tickets/{ticket_id}/confirm-collection', { params: { path, query: { lang: locale as Lang } } })),
    onSuccess: done,
  });
  const cancel = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/me/tickets/{ticket_id}/cancel', { params: { path, query: { lang: locale as Lang } } })),
    onSuccess: (d) => { setCancelling(false); done(d); },
  });
  const review = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/reviews', { body: { ticket_id: x?.id ?? '', rating, body: body.trim() || null, lang: locale as Lang } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });
  const report = useMutation({
    mutationFn: (reason: (typeof REPORT_REASONS)[number]) => call(auth.client.POST('/v1/reports', { body: { subject_type: 'business', subject_id: x?.shop.id ?? '', reason } })),
    onSuccess: () => setReporting(false),
  });
  if (!enabled || !x) return null;
  const err = confirm.error ?? cancel.error ?? review.error ?? report.error;
  const w = x.warranty;
  const date = (d: string | null | undefined) => (d ? new Date(d).toLocaleDateString(locale) : '');
  return (
    <Card testID="ticket-section">
      <View style={{ gap: 10 }}>
        <Heading>{t('repairs.title')}</Heading>
        <Text style={{ color: th.text, fontWeight: '700' }}>{`${x.item} · ${x.shop.name}`}</Text>
        <Banner kind={x.status === 'cancelled' ? 'error' : x.status === 'ready' || x.status === 'collected' ? 'success' : 'info'}>{t(`repairs.status.${x.status}`)}</Banner>
        <ProgressBar status={x.status} />
        <Muted>{`${t('repairs.promised', { date: date(x.promised_ready_at) })} · ${money(x.total_amount, x.currency)} · ${t('repairs.code')} ${x.public_code}`}</Muted>
        {x.evidence.length ? (
          <View style={{ gap: 6 }}>
            <Muted>{t('repairs.evidence.customerHint')}</Muted>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {x.evidence.map((e) => <Image key={e.id} source={{ uri: (e.variants.thumb ?? Object.values(e.variants)[0])?.url }} accessibilityLabel={t(`repairs.stages.${e.stage}`)} style={{ width: 88, height: 88, borderRadius: 8 }} />)}
            </View>
          </View>
        ) : null}
        {x.can_confirm_collection ? (
          <>
            <Muted>{t('repairs.collection.help')}</Muted>
            <Button title={t('repairs.collection.confirm')} loading={confirm.isPending} onPress={() => confirm.mutate()} testID="confirm-collection" />
          </>
        ) : null}
        {x.status === 'collected' ? <Muted>{x.collection_basis === 'auto' ? t('repairs.collection.auto') : t('repairs.collection.done', { date: date(x.collected_at) })}</Muted> : null}
        {w.state !== 'none' ? <Muted>{`${t('repairs.warranty.title')}: ${w.state === 'pending' ? t('repairs.warranty.pending', { days: w.days }) : w.state === 'active' ? t('repairs.warranty.active', { date: date(w.ends_at) }) : t('repairs.warranty.expired', { date: date(w.ends_at) })}`}</Muted> : null}
        {x.status === 'ready' || x.status === 'collected' ? <Button title={t('repairs.card.title')} variant="secondary" onPress={() => void openWarranty(x.public_code)} testID="open-warranty" /> : null}

        {x.review ? (
          <View style={{ gap: 4 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{t('reviews.mine')}</Text>
            <Stars value={x.review.rating} />
            {x.review.body ? <Text style={{ color: th.text }}>{x.review.body}</Text> : null}
            {x.review.reply_text ? <Muted>{`${t('reviews.replyLabel')}: ${x.review.reply_text}`}</Muted> : null}
          </View>
        ) : x.can_review ? (
          <View style={{ gap: 8 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{t('reviews.write')}</Text>
            <Stars value={rating} onChange={setRating} />
            <TextField label={t('reviews.body')} value={body} onChangeText={setBody} multiline maxLength={600} />
            <Button title={t('reviews.send')} disabled={rating < 1} loading={review.isPending} onPress={() => review.mutate()} testID="send-review" />
          </View>
        ) : x.review_blocker ? <Muted>{t(`reviews.blocker.${x.review_blocker}`)}</Muted> : null}

        <CustomerDeposits ticketId={x.id} />

        {x.status !== 'cancelled' ? <CustomerDisputeSection ticketId={x.id} /> : null}

        {x.can_cancel ? (
          cancelling ? (
            <>
              <Button title={t('repairs.collection.cancel')} variant="danger" loading={cancel.isPending} onPress={() => cancel.mutate()} testID="confirm-cancel-repair" />
              <Button title={t('requests.keep')} variant="secondary" onPress={() => setCancelling(false)} />
            </>
          ) : (
            <>
              <Muted>{t('repairs.collection.cancelHelp')}</Muted>
              <Button title={t('repairs.collection.cancel')} variant="ghost" onPress={() => setCancelling(true)} testID="cancel-repair" />
            </>
          )
        ) : null}

        {reporting ? (
          <View style={{ gap: 6 }}>
            <Text style={{ color: th.text }}>{t('reviews.reportReason')}</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {REPORT_REASONS.map((r) => <Chip key={r} label={t(`reviews.reportReasons.${r}`)} onPress={() => report.mutate(r)} />)}
            </View>
          </View>
        ) : report.isSuccess ? <Banner kind="success">{t('reviews.reportSent')}</Banner> : <Button title={t('reviews.report')} variant="ghost" onPress={() => setReporting(true)} />}
        {err ? <ErrorBanner error={err} /> : null}
      </View>
    </Card>
  );
}
