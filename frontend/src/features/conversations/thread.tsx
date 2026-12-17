'use client';

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { uploadGuestImage } from '@/features/shop/images';
import { problemRef } from '@/lib/api-errors';
import { publicClient } from '@/lib/public-client';
import { conversationApi, looksLikePhone, REPORT_REASONS, sideKey, type ConversationApi, type Message, type Outgoing, type ReportReason, type Side } from './api';
import { SavedReplies } from './saved-replies';

export const OPEN_POLL_MS = 5_000;
const MAX_PHOTOS = 3;
export const MAX_BODY = 1000;

export function useConversationApi(side: Side): ConversationApi {
  const auth = useAuthManager();
  return conversationApi(side, auth, publicClient());
}

const time = (iso: string) => new Date(iso).toLocaleString([], { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });

function Bubble({ m, onReport }: { m: Message; onReport: () => void }) {
  const t = useTranslations('chat');
  return (
    <li className={`flex flex-col ${m.mine ? 'items-end' : 'items-start'}`} data-testid="message">
      <div className={`max-w-[85%] space-y-1 rounded-2xl px-3 py-2 ${m.mine ? 'bg-teal-600 text-white' : 'bg-gray-100 text-gray-900'}`}>
        <span className="sr-only">{m.mine ? t('you') : t(`sender.${m.sender}`)}: </span>
        {m.hidden ? <p className="italic">{t('hidden')}</p> : null}
        {m.removed ? <p className="italic">{t('removed')}</p> : null}
        {m.body ? <p className="whitespace-pre-wrap break-words">{m.body}</p> : null}
        {m.photos.length > 0 ? (
          <ul className="flex flex-wrap gap-2">
            {m.photos.map((p, i) => {
              const small = (p.variants['w480'] ?? Object.values(p.variants)[0]) as { url?: string } | undefined;
              const large = (p.variants['w1600'] ?? small) as { url?: string } | undefined;
              return small?.url ? (
                <li key={p.id}>
                  <a href={large?.url} target="_blank" rel="noopener noreferrer"><img src={small.url} alt={t('photo', { n: i + 1 })} className="size-32 rounded-lg object-cover" /></a>
                </li>
              ) : null;
            })}
          </ul>
        ) : null}
      </div>
      <p className="flex items-center gap-2 text-xs text-gray-500">
        <time dateTime={m.created_at}>{time(m.created_at)}</time>
        {m.via === 'app' ? null : <span>{t(`via.${m.via}`)}</span>}
        {m.mine || m.hidden || m.removed ? null : (
          <button type="button" className="min-h-8 underline" onClick={onReport}>{t('report')}</button>
        )}
      </p>
    </li>
  );
}

function ReportBox({ api, conversationId, messageId, onClose }: { api: ConversationApi; conversationId: string; messageId: string; onClose: () => void }) {
  const t = useTranslations('chat');
  const tr = useTranslations();
  const [reason, setReason] = useState<ReportReason>('abuse');
  const [note, setNote] = useState('');
  const send = useMutation({ mutationFn: () => api.report(conversationId, messageId, reason, note.trim()) });
  if (send.isSuccess) return <div className="space-y-2"><Alert kind="success">{t('reported')}</Alert><Button variant="ghost" onClick={onClose}>{t('close')}</Button></div>;
  const failed = send.isError ? problemRef(send.error) : null;
  return (
    <div role="dialog" aria-label={t('reportTitle')} className="space-y-2 rounded-lg border border-gray-300 p-3">
      <p className="font-semibold">{t('reportTitle')}</p>
      <label className="block space-y-1 text-sm">
        {t('reason')}
        <select className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3" value={reason} onChange={(e) => setReason(e.target.value as ReportReason)}>
          {REPORT_REASONS.map((r) => <option key={r} value={r}>{t(`reasons.${r}`)}</option>)}
        </select>
      </label>
      <label className="block space-y-1 text-sm">
        {t('note')}
        <textarea className="w-full rounded-lg border border-gray-300 p-2" rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      {failed ? <Alert kind="error">{tr(failed.key, failed.values)}</Alert> : null}
      <Button variant="danger" loading={send.isPending} onClick={() => send.mutate()}>{t('sendReport')}</Button>
      <Button variant="ghost" onClick={onClose}>{tr('common.cancel')}</Button>
    </div>
  );
}

function Composer({ side, api, conversationId, onSent }: { side: Side; api: ConversationApi; conversationId: string; onSent: () => void }) {
  const t = useTranslations('chat');
  const tr = useTranslations();
  const auth = useAuthManager();
  const [text, setText] = useState('');
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [attach, setAttach] = useState(false);
  const [failed, setFailed] = useState<Outgoing | null>(null);
  const replies = useQuery({ queryKey: ['chat', sideKey(side), 'quick-replies'], queryFn: () => api.quickReplies() });

  const send = useMutation({
    mutationFn: (m: Outgoing) => api.send(conversationId, m),
    onSuccess: (_data, m) => {
      setFailed(null);
      // A quick reply must not wipe what the person was still typing.
      if (!m.quickReply) { setText(''); setPhotos([]); setAttach(false); }
      onSent();
    },
    onError: (_e, m) => setFailed(m),
  });
  const draft = () => {
    const body = text.trim();
    const photoIds = photos.map((p) => p.id);
    // Same text and photos as the failed attempt → same key, so it cannot be posted twice.
    const same = failed && !failed.quickReply && (failed.body ?? '') === body && failed.photoIds.join() === photoIds.join();
    return { key: same ? failed.key : crypto.randomUUID(), ...(body ? { body } : {}), photoIds };
  };
  const empty = !text.trim() && photos.length === 0;
  const problem = send.isError ? problemRef(send.error) : null;
  return (
    <div className="space-y-2 border-t border-gray-200 pt-3">
      <ul className="flex gap-2 overflow-x-auto pb-1" aria-label={t('quickReplies')}>
        {replies.data?.built_in.map((r) => (
          <li key={r.key} className="shrink-0">
            <button type="button" disabled={send.isPending} className="min-h-12 rounded-full border border-teal-600 px-4 text-sm font-medium text-teal-800 disabled:opacity-50" onClick={() => send.mutate({ key: crypto.randomUUID(), quickReply: r.key, photoIds: [] })}>{r.text}</button>
          </li>
        ))}
        {replies.data?.saved.map((r) => (
          <li key={r.id} className="shrink-0">
            <button type="button" className="min-h-12 max-w-48 truncate rounded-full border border-gray-300 px-4 text-sm" onClick={() => setText(r.body)}>{r.body}</button>
          </li>
        ))}
      </ul>
      {side.kind === 'shop' ? <SavedReplies businessId={side.businessId} saved={replies.data?.saved ?? []} /> : null}
      <label className="block space-y-1 text-sm">
        <span className="sr-only">{t('message')}</span>
        <textarea className="w-full rounded-lg border border-gray-300 p-3 text-base" rows={2} maxLength={MAX_BODY} placeholder={t('placeholder')} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      {looksLikePhone(text) ? <Alert kind="info">{t('phoneWarning')}</Alert> : null}
      {attach ? (
        <MultiPhoto
          auth={auth} purpose="message_photo" max={MAX_PHOTOS} value={photos} onChange={setPhotos} label={t('photos')} hint={t('photoHint')}
          {...(side.kind === 'guest' ? { upload: (f: File) => uploadGuestImage(publicClient(), side.token, f, 'message_photo') } : {})}
        />
      ) : (
        <Button variant="ghost" className="!w-auto" onClick={() => setAttach(true)}>{t('addPhoto')}</Button>
      )}
      {problem ? (
        <Alert kind="error">{tr(problem.key, problem.values)}</Alert>
      ) : null}
      {failed?.quickReply ? <Button variant="secondary" loading={send.isPending} onClick={() => send.mutate(failed)}>{t('retry')}</Button> : null}
      <Button disabled={empty} loading={send.isPending} onClick={() => send.mutate(draft())}>{failed && !failed.quickReply ? t('retry') : t('send')}</Button>
    </div>
  );
}

/** One conversation: history (polled), composer, block and report. */
export function Thread({ side, conversationId }: { side: Side; conversationId: string }) {
  const t = useTranslations('chat');
  const tr = useTranslations();
  const qc = useQueryClient();
  const api = useConversationApi(side);
  const scope = sideKey(side);
  const [reporting, setReporting] = useState<string | null>(null);
  const [confirmBlock, setConfirmBlock] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);
  const read = useRef(0);

  const head = useQuery({ queryKey: ['chat', scope, 'thread', conversationId], queryFn: () => api.get(conversationId), refetchInterval: OPEN_POLL_MS * 2, retry: false });
  const history = useInfiniteQuery({
    queryKey: ['chat', scope, 'messages', conversationId],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => api.messages(conversationId, pageParam),
    getNextPageParam: (last) => last.next_cursor ?? null,
    refetchInterval: OPEN_POLL_MS,
  });
  // Pages arrive newest first; the screen reads oldest first.
  const messages = useMemo(() => {
    const byId = new Map(history.data?.pages.flatMap((p) => p.items).map((m) => [m.id, m]));
    return [...byId.values()].sort((a, b) => a.seq - b.seq);
  }, [history.data]);
  const newest = messages.at(-1)?.seq ?? 0;
  const refresh = () => void qc.invalidateQueries({ queryKey: ['chat'] });

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: 'nearest' });
    if (newest <= read.current) return;
    read.current = newest;
    api.read(conversationId, newest).then(
      () => qc.invalidateQueries({ queryKey: ['chat', scope, 'unread'] }),
      () => { read.current = 0; }, // try again with the next poll
    );
    // `api` is rebuilt on every render; only a newer message should mark the thread read.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [newest, conversationId]);

  const block = useMutation({
    mutationFn: (blocked: boolean) => api.setBlocked(conversationId, blocked),
    onSuccess: () => { setConfirmBlock(false); refresh(); },
  });

  if (head.isError) return <Alert kind="error">{t('notFound')}</Alert>;
  const c = head.data;
  if (!c) return <div role="status" aria-busy="true" className="p-4 text-gray-600">…</div>;
  return (
    <section aria-label={t('threadWith', { name: c.title })} className="space-y-3">
      <header className="space-y-1">
        <h2 className="text-xl font-semibold">{c.title}</h2>
        <p className="text-sm text-gray-600">{c.item} · {c.district_name}</p>
        <p className="text-xs text-gray-600">{t('private')}</p>
      </header>
      {history.hasNextPage ? <Button variant="ghost" loading={history.isFetchingNextPage} onClick={() => void history.fetchNextPage()}>{t('earlier')}</Button> : null}
      {history.isError ? <Alert kind="error">{tr('errors.generic')}</Alert> : null}
      {history.isSuccess && messages.length === 0 ? <p className="text-sm text-gray-600">{t('noMessages')}</p> : null}
      <ul className="max-h-[50vh] space-y-2 overflow-y-auto" aria-live="polite">
        {messages.map((m) => <Bubble key={m.id} m={m} onReport={() => setReporting(m.id)} />)}
        <li aria-hidden><div ref={bottom} /></li>
      </ul>
      {reporting ? <ReportBox api={api} conversationId={conversationId} messageId={reporting} onClose={() => setReporting(null)} /> : null}
      {c.can_write ? (
        <Composer side={side} api={api} conversationId={conversationId} onSent={refresh} />
      ) : (
        <Alert kind="info">{t(`closed.${c.closed_reason ?? 'request_closed'}`)}</Alert>
      )}
      {c.blocked_by_me ? (
        <Button variant="secondary" loading={block.isPending} onClick={() => block.mutate(false)}>{t('unblock')}</Button>
      ) : confirmBlock ? (
        <div className="space-y-2">
          <p>{t(side.kind === 'shop' ? 'blockCustomerConfirm' : 'blockShopConfirm')}</p>
          <Button variant="danger" loading={block.isPending} onClick={() => block.mutate(true)}>{t('block')}</Button>
          <Button variant="secondary" onClick={() => setConfirmBlock(false)}>{tr('common.cancel')}</Button>
        </div>
      ) : (
        <Button variant="ghost" onClick={() => setConfirmBlock(true)}>{t('block')}</Button>
      )}
      {block.isError ? <Alert kind="error">{tr(problemRef(block.error).key as never)}</Alert> : null}
    </section>
  );
}
