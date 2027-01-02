import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Image, ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { callTagged } from '@/features/quotes/model';
import { money } from '@/features/quotes/model';
import { PhotoStrip, type Photo } from '@/features/shop/PhotoStrip';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, Chip, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';
import { AssignTechnician } from '@/features/devices/AssignTechnician';
import { ShopTicketDevice } from '@/features/devices/RepairDevice';
import { ShopOpenDispute } from '@/features/disputes/DisputeScreens';
import { CANCEL_REASONS, STAGES, canCancel, FLOW, openWarranty, primaryStep } from './model';
import { ProgressBar } from './ProgressBar';
import { TicketCommission } from '@/features/commission/Shop';
import { ShopTicketDeposits } from '@/features/deposits/Deposits';

type Stage = (typeof STAGES)[number];
type Cancel = (typeof CANCEL_REASONS)[number];

export function ShopRepairScreen({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [note, setNote] = useState('');
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [stage, setStage] = useState<Stage>('repaired');
  const [cancelling, setCancelling] = useState(false);
  const path = { business_id: businessId, ticket_id: ticketId };
  const key = ['shop-ticket', ticketId, locale];
  const q = useQuery({
    queryKey: key,
    queryFn: () => callTagged(auth.client.GET('/v1/businesses/{business_id}/tickets/{ticket_id}', { params: { path, query: { lang: locale } } })),
  });
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: key }), qc.invalidateQueries({ queryKey: ['shop-tickets', businessId] })]);
  const etag = q.data?.etag ?? '';
  const move = useMutation({
    mutationFn: (v: { to: string; cancel_reason?: Cancel }) =>
      call(auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/transition', {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        params: { path, header: { 'If-Match': etag }, query: { lang: locale } }, body: { to: v.to as any, note: note.trim() || null, cancel_reason: v.cancel_reason ?? null },
      })),
    onSuccess: async () => { setNote(''); setCancelling(false); await refresh(); },
    onError: () => void refresh(),
  });
  const evidence = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/evidence', { params: { path, query: { lang: locale } }, body: { stage, media_ids: photos.map((p) => p.id) } })),
    onSuccess: async () => { setPhotos([]); await refresh(); },
  });
  const remove = useMutation({
    mutationFn: (linkId: string) => call(auth.client.DELETE('/v1/businesses/{business_id}/tickets/{ticket_id}/evidence/{link_id}', { params: { path: { ...path, link_id: linkId } } })),
    onSuccess: () => refresh(),
  });
  const handover = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/tickets/{ticket_id}/handover', { params: { path, header: { 'If-Match': etag }, query: { lang: locale } } })),
    onSuccess: () => refresh(),
    onError: () => void refresh(),
  });

  if (!q.data) return q.isError ? <RetryBlock error={q.error} onRetry={() => void q.refetch()} /> : <Loading />;
  const x = q.data.data;
  const next = primaryStep(x.next_steps ?? []);
  const final = x.status === 'collected' || x.status === 'cancelled';
  const err = move.error ?? evidence.error ?? remove.error ?? handover.error;
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}>
      <Heading>{x.item}</Heading>
      <Muted>{`${t(`repairs.status.${x.status}`)} · ${money(x.total_amount, x.currency)} · ${t('repairs.code')} ${x.public_code}`}</Muted>
      {x.overdue ? <Banner kind="error">{t('repairs.overdue')}</Banner> : null}
      <ProgressBar status={x.status} />
      {x.status === 'cancelled' ? null : (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          {FLOW.map((s) => {
            const now = s === (x.status === 'parts_ordered' ? 'diagnosed' : x.status);
            return (
              <View key={s} accessibilityState={{ selected: now }} style={{ paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999, borderWidth: 1, borderColor: now ? th.fill : th.border, backgroundColor: now ? th.fill : 'transparent' }}>
                <Text style={{ fontSize: 13, color: now ? th.onPrimary : th.textMuted }}>{t(`repairs.status.${s}`)}</Text>
              </View>
            );
          })}
        </View>
      )}
      {x.cancel_reason ? <Muted>{t('repairs.cancelledBecause', { reason: t(`repairs.cancelReasons.${x.cancel_reason}`) })}</Muted> : null}

      {!final && next ? (
        <Card>
          <View style={{ gap: 8 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{t('repairs.next')}</Text>
            <TextField label={t('repairs.note')} value={note} onChangeText={setNote} maxLength={200} />
            <Button title={t(`repairs.move.${next}`)} loading={move.isPending} onPress={() => move.mutate({ to: next })} testID="move-next" />
            {(x.next_steps ?? []).filter((s) => s !== next && s !== 'cancelled').map((s) => (
              <Button key={s} title={t(`repairs.move.${s}`)} variant="secondary" disabled={move.isPending} onPress={() => move.mutate({ to: s })} />
            ))}
          </View>
        </Card>
      ) : null}
      {next === 'ready' && x.evidence.length === 0 ? <Banner kind="info">{t('repairs.evidence.required')}</Banner> : null}

      {x.status === 'ready' && !x.handed_over_at ? (
        <Card>
          <View style={{ gap: 8 }}>
            <Muted>{t('repairs.handover.help')}</Muted>
            <Button title={t('repairs.handover.action')} loading={handover.isPending} onPress={() => handover.mutate()} testID="handover" />
          </View>
        </Card>
      ) : null}
      {x.status === 'ready' && x.handed_over_at ? <Banner kind="info">{t('repairs.handover.waiting')}</Banner> : null}

      <ShopTicketDeposits businessId={businessId} ticketId={ticketId} />

      <TicketCommission businessId={businessId} ticketId={ticketId} />

      {!final ? (
        <Card>
          <View style={{ gap: 8 }}>
            <Text style={{ color: th.text, fontWeight: '700' }}>{t('repairs.evidence.title')}</Text>
            <Muted>{t('repairs.evidence.hint')}</Muted>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {STAGES.map((s) => <Chip key={s} label={t(`repairs.stages.${s}`)} selected={s === stage} onPress={() => setStage(s)} />)}
            </View>
            <PhotoStrip photos={photos} onChange={setPhotos} purpose="evidence" max={8} cameraOnly label={t('repairs.evidence.add')} />
            {photos.length ? <Button title={t('repairs.evidence.add')} loading={evidence.isPending} onPress={() => evidence.mutate()} testID="save-evidence" /> : null}
          </View>
        </Card>
      ) : null}
      {x.evidence.length === 0 ? <Muted>{t('repairs.evidence.none')}</Muted> : (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {x.evidence.map((e) => (
            <View key={e.id} style={{ gap: 4 }}>
              <Image source={{ uri: (e.variants.thumb ?? Object.values(e.variants)[0])?.url }} accessibilityLabel={t(`repairs.stages.${e.stage}`)} style={{ width: 96, height: 96, borderRadius: 8 }} />
              <Muted>{t(`repairs.stages.${e.stage}`)}</Muted>
              {!final ? <Button title={t('repairs.evidence.remove')} variant="ghost" onPress={() => remove.mutate(e.id)} /> : null}
            </View>
          ))}
        </View>
      )}

      {!final && canCancel(x.next_steps ?? []) ? (
        cancelling ? (
          <Card>
            <View style={{ gap: 8 }}>
              <Text style={{ color: th.text, fontWeight: '700' }}>{t('repairs.cancelReasonTitle')}</Text>
              {CANCEL_REASONS.map((r) => <Button key={r} title={t(`repairs.cancelReasons.${r}`)} variant="secondary" onPress={() => move.mutate({ to: 'cancelled', cancel_reason: r })} />)}
            </View>
          </Card>
        ) : <Button title={t('repairs.move.cancelled')} variant="ghost" onPress={() => setCancelling(true)} testID="cancel-repair" />
      ) : null}
      {err ? <ErrorBanner error={err} onReload={() => { move.reset(); evidence.reset(); remove.reset(); handover.reset(); void refresh(); }} /> : null}

      <Heading>{t('repairs.history')}</Heading>
      {x.events.map((e) => (
        <Muted key={e.id}>{`${new Date(e.created_at).toLocaleString(locale)} · ${t(`repairs.actor.${e.actor_kind}`)} · ${e.kind === 'handover' ? t('repairs.handoverEvent') : e.kind === 'assign' ? t('repairs.assignEvent') : t(`repairs.status.${e.to_status}`)}${e.note ? ` — ${e.note}` : ''}`}</Muted>
      ))}
      {!final ? <AssignTechnician businessId={businessId} ticketId={ticketId} etag={etag} current={x.technician_user_id ?? null} /> : null}
      <ShopTicketDevice businessId={businessId} ticketId={ticketId} />
      {x.status === 'ready' || x.status === 'collected' ? <Button title={t('repairs.card.title')} variant="secondary" onPress={() => void openWarranty(x.public_code)} testID="open-warranty" /> : null}
      {x.status === 'ready' || x.status === 'collected' ? <ShopOpenDispute businessId={businessId} ticketId={ticketId} /> : null}
    </ScrollView>
  );
}
