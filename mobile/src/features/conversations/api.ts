import { useQuery } from '@tanstack/react-query';
import type { AuthManager } from '@rekebo/api-client';
import { useAuthManager, useAuthState } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import type { Outgoing, ReportReason, Side } from './model';

type Lang = 'rw' | 'en' | 'fr';

/** 204 responses carry no body; only the status matters. */
async function done(request: Promise<{ data?: unknown; error?: unknown; response: Response }>): Promise<void> {
  const r = await request;
  if (!r.response.ok) await call(Promise.resolve(r));
}

const sendBody = (m: Outgoing) => ({
  ...(m.body ? { body: m.body } : {}),
  ...(m.quickReply ? { quick_reply: m.quickReply } : {}),
  photo_media_ids: m.photoIds,
});

/** One surface for both sides, so the screens never branch on paths. */
export function conversationApi(client: AuthManager['client'], side: Side, lang: Lang) {
  const business_id = side.businessId;
  if (business_id) {
    const thread = (conversation_id: string) => ({ business_id, conversation_id });
    return {
      list: (cursor: string | null) =>
        call(client.GET('/v1/businesses/{business_id}/conversations', { params: { path: { business_id }, query: { lang, ...(cursor ? { cursor } : {}) } } })),
      unread: () => call(client.GET('/v1/businesses/{business_id}/conversations/unread', { params: { path: { business_id } } })),
      open: (requestId: string) =>
        call(client.POST('/v1/businesses/{business_id}/conversations', { params: { path: { business_id }, query: { lang } }, body: { request_id: requestId } })),
      get: (id: string) => call(client.GET('/v1/businesses/{business_id}/conversations/{conversation_id}', { params: { path: thread(id), query: { lang } } })),
      messages: (id: string, cursor: string | null) =>
        call(client.GET('/v1/businesses/{business_id}/conversations/{conversation_id}/messages', { params: { path: thread(id), query: cursor ? { cursor } : {} } })),
      send: (id: string, m: Outgoing) =>
        call(client.POST('/v1/businesses/{business_id}/conversations/{conversation_id}/messages', { params: { path: thread(id), header: { 'Idempotency-Key': m.key } }, body: sendBody(m) })),
      read: (id: string, seq: number) => done(client.POST('/v1/businesses/{business_id}/conversations/{conversation_id}/read', { params: { path: thread(id) }, body: { seq } })),
      setBlocked: (id: string, blocked: boolean) => {
        const path = '/v1/businesses/{business_id}/conversations/{conversation_id}/block';
        return done(blocked ? client.PUT(path, { params: { path: thread(id) } }) : client.DELETE(path, { params: { path: thread(id) } }));
      },
      report: (id: string, message_id: string, reason: ReportReason) =>
        call(client.POST('/v1/businesses/{business_id}/conversations/{conversation_id}/messages/{message_id}/report', { params: { path: { ...thread(id), message_id } }, body: { reason } })),
      quickReplies: () => call(client.GET('/v1/businesses/{business_id}/conversations/quick-replies', { params: { path: { business_id }, query: { lang } } })),
    };
  }
  const thread = (conversation_id: string) => ({ conversation_id });
  return {
    list: (cursor: string | null) => call(client.GET('/v1/conversations', { params: { query: { lang, ...(cursor ? { cursor } : {}) } } })),
    unread: () => call(client.GET('/v1/conversations/unread', {})),
    open: (requestId: string, businessId = '') =>
      call(client.POST('/v1/conversations', { params: { query: { lang } }, body: { request_id: requestId, business_id: businessId } })),
    get: (id: string) => call(client.GET('/v1/conversations/{conversation_id}', { params: { path: thread(id), query: { lang } } })),
    messages: (id: string, cursor: string | null) =>
      call(client.GET('/v1/conversations/{conversation_id}/messages', { params: { path: thread(id), query: cursor ? { cursor } : {} } })),
    send: (id: string, m: Outgoing) =>
      call(client.POST('/v1/conversations/{conversation_id}/messages', { params: { path: thread(id), header: { 'Idempotency-Key': m.key } }, body: sendBody(m) })),
    read: (id: string, seq: number) => done(client.POST('/v1/conversations/{conversation_id}/read', { params: { path: thread(id) }, body: { seq } })),
    setBlocked: (id: string, blocked: boolean) => {
      const path = '/v1/conversations/{conversation_id}/block';
      return done(blocked ? client.PUT(path, { params: { path: thread(id) } }) : client.DELETE(path, { params: { path: thread(id) } }));
    },
    report: (id: string, message_id: string, reason: ReportReason) =>
      call(client.POST('/v1/conversations/{conversation_id}/messages/{message_id}/report', { params: { path: { conversation_id: id, message_id } }, body: { reason } })),
    quickReplies: () => call(client.GET('/v1/conversations/quick-replies', { params: { query: { lang } } })),
  };
}

export function useConversationApi(side: Side) {
  const auth = useAuthManager();
  const { locale } = useI18n();
  return conversationApi(auth.client, side, locale as Lang);
}

/** Unread messages for one side; drives the badges. */
export function useUnreadMessages(side: Side = {}): number {
  const api = useConversationApi(side);
  const signedIn = useAuthState().status === 'authenticated';
  const q = useQuery({
    queryKey: ['chat', side.businessId ?? 'me', 'unread'],
    enabled: signedIn,
    refetchInterval: 30_000,
    queryFn: () => api.unread(),
  });
  return q.data?.unread ?? 0;
}
