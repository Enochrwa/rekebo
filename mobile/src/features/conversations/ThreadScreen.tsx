import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState, type ComponentRef } from 'react';
import { Image, KeyboardAvoidingView, Platform, ScrollView, Text, View } from 'react-native';
import { PhotoStrip, type Photo } from '@/features/shop/PhotoStrip';
import { newKey } from '@/features/quotes/model';
import { useAuthManager } from '@/auth/auth-provider';
import { useI18n } from '@/lib/i18n';
import { isNetworkError } from '@/lib/call';
import { uploadChatPhoto } from '@/lib/media';
import { CHAT_KIND, type QueuedChat } from '@/lib/outbox-handlers';
import { useOutbox } from '@/lib/outbox-provider';
import { Banner, Button, Chip, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';
import { useConversationApi } from './api';
import { inOrder, looksLikePhone, MAX_BODY, MAX_PHOTOS, REPORT_REASONS, type Message, type Outgoing, type Side } from './model';

function Bubble({ m, onReport }: { m: Message; onReport: () => void }) {
  const { t } = useI18n();
  const th = useTheme();
  const who = m.mine ? t('chat.you') : t(`chat.sender.${m.sender}`);
  const fg = m.mine ? th.onPrimary : th.text;
  return (
    <View testID={`message-${m.id}`} style={{ alignItems: m.mine ? 'flex-end' : 'flex-start', gap: 2 }}>
      <View style={{ maxWidth: '85%', borderRadius: 16, padding: 10, gap: 6, backgroundColor: m.mine ? th.primary : th.card }}>
        {m.hidden ? <Text style={{ color: fg, fontStyle: 'italic' }}>{t('chat.hidden')}</Text> : null}
        {m.removed ? <Text style={{ color: fg, fontStyle: 'italic' }}>{t('chat.removed')}</Text> : null}
        {m.body ? <Text selectable style={{ color: fg, fontSize: 16 }}>{m.body}</Text> : null}
        {m.photos.map((p, i) => {
          const url = ((p.variants['w480'] ?? Object.values(p.variants)[0]) as { url?: string } | undefined)?.url;
          return url ? <Image key={p.id} source={{ uri: url }} accessibilityLabel={t('chat.photo', { n: i + 1 })} style={{ width: 200, height: 200, borderRadius: 8 }} /> : null;
        })}
      </View>
      <Muted>{[who, new Date(m.created_at).toLocaleString(), m.via === 'app' ? null : t(`chat.via.${m.via}`)].filter(Boolean).join(' · ')}</Muted>
      {m.mine || m.hidden || m.removed ? null : <Button title={t('chat.report')} variant="ghost" onPress={onReport} testID={`report-${m.id}`} />}
    </View>
  );
}

/** One conversation: history (polled), quick replies, photos, block and report. */
export function ThreadScreen({ side, conversationId }: { side: Side; conversationId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const qc = useQueryClient();
  const api = useConversationApi(side);
  const auth = useAuthManager();
  const box = useOutbox();
  const scope = side.businessId ?? 'me';
  const [text, setText] = useState('');
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [attach, setAttach] = useState(false);
  const [failed, setFailed] = useState<Outgoing | null>(null);
  const [reporting, setReporting] = useState<string | null>(null);
  const [confirmBlock, setConfirmBlock] = useState(false);
  const readSeq = useRef(0);
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);

  const head = useQuery({ queryKey: ['chat', scope, 'thread', conversationId], queryFn: () => api.get(conversationId), refetchInterval: 10_000 });
  const history = useInfiniteQuery({
    queryKey: ['chat', scope, 'messages', conversationId],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => api.messages(conversationId, pageParam),
    getNextPageParam: (l) => l.next_cursor ?? null,
    refetchInterval: 5_000,
  });
  const replies = useQuery({ queryKey: ['chat', scope, 'quick-replies'], queryFn: () => api.quickReplies() });
  const messages = useMemo(() => inOrder(history.data?.pages ?? []), [history.data]);
  const newest = messages[messages.length - 1]?.seq ?? 0;
  const refresh = () => void qc.invalidateQueries({ queryKey: ['chat'] });

  useEffect(() => {
    if (newest <= readSeq.current) return;
    readSeq.current = newest;
    api.read(conversationId, newest).then(
      () => qc.invalidateQueries({ queryKey: ['chat', scope, 'unread'] }),
      () => { readSeq.current = 0; }, // try again with the next poll
    );
    // `api` is rebuilt on every render; only a newer message should mark the thread read.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [newest, conversationId]);

  // Messages written without a connection wait on this phone (same key on replay: never posted twice).
  const waiting = box.items.filter((i) => i.kind === CHAT_KIND && (i.payload as Partial<QueuedChat>).conversationId === conversationId);
  const waitingCount = waiting.length;
  const prevWaiting = useRef(waitingCount);
  useEffect(() => {
    if (waitingCount < prevWaiting.current) refresh();
    prevWaiting.current = waitingCount;
    // `refresh` only invalidates queries; a shrinking queue means something just went out.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waitingCount]);

  const send = useMutation({
    mutationFn: (m: Outgoing) => api.send(conversationId, m),
    onSuccess: (_d, m) => {
      setFailed(null);
      if (!m.quickReply) { setText(''); setPhotos([]); setAttach(false); }
      refresh();
    },
    onError: (e, m) => {
      if (isNetworkError(e) && box.ready) {
        const queued: QueuedChat = { side, conversationId, message: m, lang: locale as 'rw' | 'en' | 'fr' };
        void box.enqueue(CHAT_KIND, queued, m.key);
        setFailed(null);
        if (!m.quickReply) { setText(''); setPhotos([]); setAttach(false); }
        return;
      }
      setFailed(m);
    },
  });
  const block = useMutation({ mutationFn: (on: boolean) => api.setBlocked(conversationId, on), onSuccess: () => { setConfirmBlock(false); refresh(); } });
  const report = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: (typeof REPORT_REASONS)[number] }) => api.report(conversationId, id, reason),
    onSuccess: () => setReporting(null),
  });

  const draft = (): Outgoing => {
    const body = text.trim();
    const photoIds = photos.map((p) => p.id);
    // Same text and photos as the failed attempt → same key, so it cannot be posted twice.
    const same = failed && !failed.quickReply && (failed.body ?? '') === body && failed.photoIds.join() === photoIds.join();
    return { key: same ? failed.key : newKey(), ...(body ? { body } : {}), photoIds };
  };

  const c = head.data;
  if (!c) return head.isError ? <RetryBlock error={head.error} onRetry={() => void head.refetch()} /> : <Loading />;
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: th.surface }} {...(Platform.OS === 'ios' ? { behavior: 'padding' as const } : {})}>
      <ScrollView
        ref={scroll}
        onContentSizeChange={() => scroll.current?.scrollToEnd?.({ animated: false })}
        contentContainerStyle={{ padding: 16, gap: 12 }}
        keyboardShouldPersistTaps="handled"
      >
        <Heading>{c.title}</Heading>
        <Muted>{`${c.item} · ${c.district_name}`}</Muted>
        <Muted>{t('chat.private')}</Muted>
        {history.hasNextPage ? <Button title={t('chat.earlier')} variant="secondary" loading={history.isFetchingNextPage} onPress={() => void history.fetchNextPage()} /> : null}
        {history.isError ? <RetryBlock error={history.error} hasCache={!!history.data} onRetry={() => void history.refetch()} /> : null}
        {history.isSuccess && messages.length === 0 ? <Muted>{t('chat.noMessages')}</Muted> : null}
        {messages.map((m) => <Bubble key={m.id} m={m} onReport={() => { report.reset(); setReporting(m.id); }} />)}
        {waiting.map((w) => {
          const q = w.payload as Partial<QueuedChat>;
          return (
            <View key={w.id} testID={`queued-${w.id}`} style={{ alignItems: 'flex-end', gap: 2 }}>
              <View style={{ maxWidth: '85%', borderRadius: 16, padding: 10, backgroundColor: th.card, opacity: 0.8 }}>
                <Text style={{ color: th.text, fontSize: 16 }}>{q.message?.body ?? q.message?.quickReply ?? t('chat.photo', { n: 1 })}</Text>
              </View>
              <Muted>{w.status === 'failed' ? t('outbox.status.failed') : t('outbox.status.pending')}</Muted>
            </View>
          );
        })}
        {waitingCount > 0 ? <Banner>{t('chat.queued')}</Banner> : null}
        {report.isSuccess ? <Banner kind="success">{t('chat.reported')}</Banner> : null}
        {reporting ? (
          <View style={{ gap: 8 }}>
            <Heading>{t('chat.reportTitle')}</Heading>
            {REPORT_REASONS.map((reason) => (
              <Button key={reason} title={t(`chat.reasons.${reason}`)} variant="secondary" disabled={report.isPending} onPress={() => report.mutate({ id: reporting, reason })} testID={`reason-${reason}`} />
            ))}
            {report.isError ? <ErrorBanner error={report.error} /> : null}
            <Button title={t('common.cancel')} variant="ghost" onPress={() => setReporting(null)} />
          </View>
        ) : null}

        {c.can_write ? (
          <View style={{ gap: 8 }}>
            <ScrollView horizontal accessibilityLabel={t('chat.quickReplies')} contentContainerStyle={{ gap: 8 }} keyboardShouldPersistTaps="handled">
              {replies.data?.built_in.map((r) => (
                <Chip key={r.key} label={r.text} onPress={() => { if (!send.isPending) send.mutate({ key: newKey(), quickReply: r.key, photoIds: [] }); }} testID={`quick-${r.key}`} />
              ))}
              {replies.data?.saved.map((r) => <Chip key={r.id} label={r.body} onPress={() => setText(r.body)} testID={`saved-${r.id}`} />)}
            </ScrollView>
            <TextField label={t('chat.message')} placeholder={t('chat.placeholder')} value={text} onChangeText={setText} multiline maxLength={MAX_BODY} />
            {looksLikePhone(text) ? <Banner>{t('chat.phoneWarning')}</Banner> : null}
            {attach ? (
              <>
                <Muted>{t('chat.photoHint')}</Muted>
                <PhotoStrip photos={photos} onChange={setPhotos} purpose="request_photo" max={MAX_PHOTOS} label={t('chat.photos')} upload={(uri, mime) => uploadChatPhoto(auth, uri, mime)} />
              </>
            ) : (
              <Button title={t('chat.addPhoto')} variant="ghost" onPress={() => setAttach(true)} testID="add-photo" />
            )}
            {send.isError ? <ErrorBanner error={send.error} /> : null}
            {failed?.quickReply ? <Button title={t('chat.retry')} variant="secondary" loading={send.isPending} onPress={() => send.mutate(failed)} testID="retry-quick" /> : null}
            <Button title={failed && !failed.quickReply ? t('chat.retry') : t('chat.send')} disabled={!text.trim() && photos.length === 0} loading={send.isPending} onPress={() => send.mutate(draft())} testID="send-message" />
          </View>
        ) : (
          <Banner>{t(`chat.closed.${c.closed_reason ?? 'request_closed'}`)}</Banner>
        )}

        {c.blocked_by_me ? (
          <Button title={t('chat.unblock')} variant="secondary" loading={block.isPending} onPress={() => block.mutate(false)} testID="unblock" />
        ) : confirmBlock ? (
          <View style={{ gap: 8 }}>
            <Muted>{t(side.businessId ? 'chat.blockCustomerConfirm' : 'chat.blockShopConfirm')}</Muted>
            <Button title={t('chat.block')} variant="danger" loading={block.isPending} onPress={() => block.mutate(true)} testID="confirm-block" />
            <Button title={t('common.cancel')} variant="secondary" onPress={() => setConfirmBlock(false)} />
          </View>
        ) : (
          <Button title={t('chat.block')} variant="ghost" onPress={() => setConfirmBlock(true)} testID="block" />
        )}
        {block.isError ? <ErrorBanner error={block.error} /> : null}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
