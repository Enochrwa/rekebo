import { unwrap, type ApiClient, type AuthManager, type components } from '@rekebo/api-client';
import { resizeImage, type Uploaded } from '@/features/shop/images';
import { apiLang } from '@/lib/public-client';

export type Conversation = components['schemas']['ConversationOut'];
export type Message = components['schemas']['MessageOut'];
export type QuickReplies = components['schemas']['QuickRepliesOut'];
export type ReportReason = components['schemas']['MessageReportIn']['reason'];
export const REPORT_REASONS = ['abuse', 'personal_data', 'spam', 'scam', 'other'] as const satisfies readonly ReportReason[];

export interface Outgoing {
  /** Idempotency key: a retry of the same draft can never post twice. */
  key: string;
  body?: string;
  quickReply?: string;
  photoIds: string[];
}

/** Who is talking: a shop member, a signed-in customer, or a phone-verified guest. */
export type Side =
  | { kind: 'shop'; businessId: string }
  | { kind: 'customer' }
  | { kind: 'guest'; token: string };

export const sideKey = (side: Side): string =>
  side.kind === 'shop' ? `shop:${side.businessId}` : side.kind === 'guest' ? 'guest' : 'me';

const sendBody = (m: Outgoing) => ({
  ...(m.body ? { body: m.body } : {}),
  ...(m.quickReply ? { quick_reply: m.quickReply } : {}),
  photo_media_ids: m.photoIds,
});

export interface ConversationApi {
  list(q: { cursor?: string | null; requestId?: string; needsReply?: boolean }): Promise<components['schemas']['ConversationPage']>;
  unread(): Promise<components['schemas']['UnreadOut']>;
  open(args: { requestId: string; businessId?: string }): Promise<Conversation>;
  get(id: string): Promise<Conversation>;
  messages(id: string, cursor: string | null): Promise<components['schemas']['MessagePage']>;
  send(id: string, message: Outgoing): Promise<Message>;
  read(id: string, seq: number): Promise<void>;
  setBlocked(id: string, blocked: boolean): Promise<void>;
  report(id: string, messageId: string, reason: ReportReason, note: string): Promise<void>;
  quickReplies(): Promise<QuickReplies>;
}

/** For endpoints that answer 204. */
const done = (r: { response: Response; error?: unknown }): void => {
  if (!r.response.ok) unwrap(r as never);
};

function shopApi(client: AuthManager['client'], business_id: string): ConversationApi {
  const thread = (conversation_id: string) => ({ business_id, conversation_id });
  return {
    list: async ({ cursor, requestId, needsReply }) =>
      unwrap(await client.GET('/v1/businesses/{business_id}/conversations', {
        params: { path: { business_id }, query: { lang: apiLang(), ...(cursor ? { cursor } : {}), ...(requestId ? { request_id: requestId } : {}), ...(needsReply ? { needs_reply: true } : {}) } },
      })),
    unread: async () => unwrap(await client.GET('/v1/businesses/{business_id}/conversations/unread', { params: { path: { business_id } } })),
    open: async ({ requestId }) =>
      unwrap(await client.POST('/v1/businesses/{business_id}/conversations', { params: { path: { business_id }, query: { lang: apiLang() } }, body: { request_id: requestId } })),
    get: async (id) =>
      unwrap(await client.GET('/v1/businesses/{business_id}/conversations/{conversation_id}', { params: { path: thread(id), query: { lang: apiLang() } } })),
    messages: async (id, cursor) =>
      unwrap(await client.GET('/v1/businesses/{business_id}/conversations/{conversation_id}/messages', { params: { path: thread(id), query: cursor ? { cursor } : {} } })),
    send: async (id, m) =>
      unwrap(await client.POST('/v1/businesses/{business_id}/conversations/{conversation_id}/messages', {
        params: { path: thread(id), header: { 'Idempotency-Key': m.key } }, body: sendBody(m),
      })),
    read: async (id, seq) =>
      done(await client.POST('/v1/businesses/{business_id}/conversations/{conversation_id}/read', { params: { path: thread(id) }, body: { seq } })),
    setBlocked: async (id, blocked) => {
      const path = '/v1/businesses/{business_id}/conversations/{conversation_id}/block';
      done(blocked ? await client.PUT(path, { params: { path: thread(id) } }) : await client.DELETE(path, { params: { path: thread(id) } }));
    },
    report: async (id, message_id, reason, note) => {
      unwrap(await client.POST('/v1/businesses/{business_id}/conversations/{conversation_id}/messages/{message_id}/report', {
        params: { path: { ...thread(id), message_id } }, body: { reason, ...(note ? { note } : {}) },
      }));
    },
    quickReplies: async () =>
      unwrap(await client.GET('/v1/businesses/{business_id}/conversations/quick-replies', { params: { path: { business_id }, query: { lang: apiLang() } } })),
  };
}

function customerApi(client: ApiClient, guestToken: string | null): ConversationApi {
  const header = (guestToken ? { 'X-Guest-Token': guestToken } : {}) as never;
  const thread = (conversation_id: string) => ({ conversation_id });
  return {
    list: async ({ cursor, requestId }) =>
      unwrap(await client.GET('/v1/conversations', {
        params: { header, query: { lang: apiLang(), ...(cursor ? { cursor } : {}), ...(requestId ? { request_id: requestId } : {}) } },
      })),
    unread: async () => unwrap(await client.GET('/v1/conversations/unread', { params: { header } })),
    open: async ({ requestId, businessId }) =>
      unwrap(await client.POST('/v1/conversations', { params: { header, query: { lang: apiLang() } }, body: { request_id: requestId, business_id: businessId ?? '' } })),
    get: async (id) =>
      unwrap(await client.GET('/v1/conversations/{conversation_id}', { params: { header, path: thread(id), query: { lang: apiLang() } } })),
    messages: async (id, cursor) =>
      unwrap(await client.GET('/v1/conversations/{conversation_id}/messages', { params: { header, path: thread(id), query: cursor ? { cursor } : {} } })),
    send: async (id, m) =>
      unwrap(await client.POST('/v1/conversations/{conversation_id}/messages', {
        params: { header: { ...(header as object), 'Idempotency-Key': m.key }, path: thread(id) }, body: sendBody(m),
      })),
    read: async (id, seq) =>
      done(await client.POST('/v1/conversations/{conversation_id}/read', { params: { header, path: thread(id) }, body: { seq } })),
    setBlocked: async (id, blocked) => {
      const path = '/v1/conversations/{conversation_id}/block';
      done(blocked ? await client.PUT(path, { params: { header, path: thread(id) } }) : await client.DELETE(path, { params: { header, path: thread(id) } }));
    },
    report: async (id, message_id, reason, note) => {
      unwrap(await client.POST('/v1/conversations/{conversation_id}/messages/{message_id}/report', {
        params: { header, path: { conversation_id: id, message_id } }, body: { reason, ...(note ? { note } : {}) },
      }));
    },
    quickReplies: async () => unwrap(await client.GET('/v1/conversations/quick-replies', { params: { query: { lang: apiLang() } } })),
  };
}

export function conversationApi(side: Side, auth: AuthManager, pub: ApiClient): ConversationApi {
  if (side.kind === 'shop') return shopApi(auth.client, side.businessId);
  return side.kind === 'guest' ? customerApi(pub, side.token) : customerApi(auth.client, null);
}

/** A Rwandan mobile number typed into a message: warn before the sender gives theirs away. */
export const looksLikePhone = (text: string): boolean => /(?:\+?250[\s.-]?|\b0)7[2389](?:[\s.-]?\d){7}\b/.test(text);

/** Chat photos have their own upload endpoints, for accounts and phone-verified guests alike. */
export async function uploadChatPhoto(side: Side, auth: AuthManager, pub: ApiClient, file: File): Promise<Uploaded> {
  const client = side.kind === 'guest' ? pub : auth.client;
  const header = (side.kind === 'guest' ? { 'X-Guest-Token': side.token } : {}) as never;
  const blob = await resizeImage(file, 1600);
  const created = unwrap(
    await client.POST('/v1/conversations/photos', { params: { header }, body: { content_type: (blob.type || file.type) as 'image/jpeg', size_bytes: blob.size } }),
  );
  const put = await fetch(created.url, { method: created.method, headers: created.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  const done = unwrap(await client.POST('/v1/conversations/photos/{media_id}/complete', { params: { header, path: { media_id: created.id } } }));
  const variants = Object.fromEntries(Object.entries(done.variants).map(([name, url]) => [name, { url, width: 0, height: 0 }]));
  return { id: done.id, variants };
}
