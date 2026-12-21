import type { AuthManager } from '@rekebo/api-client';
import { conversationApi } from '@/features/conversations/api';
import type { Outgoing, Side } from '@/features/conversations/model';
import { toBody, type Draft } from '@/features/requests/model';
import { call } from './call';
import { uploadPhoto } from './media';
import type { Handler } from './outbox';

type Lang = 'rw' | 'en' | 'fr';

export interface QueuedPhoto {
  uri: string;
  mime: string | null;
  /** Set as soon as the photo has been uploaded, so a replay never uploads it twice. */
  mediaId?: string;
  /** Created on the server, bytes not confirmed yet: the next replay finishes this one instead of creating another. */
  pendingId?: string;
}

export interface QueuedRequest extends Record<string, unknown> {
  draft: Draft;
  photos: QueuedPhoto[];
  lang: Lang;
}

export interface QueuedChat extends Record<string, unknown> {
  side: Side;
  conversationId: string;
  message: Outgoing;
  lang: Lang;
}

export const REQUEST_KIND = 'request.create';
export const CHAT_KIND = 'chat.send';

/** Photos first (each one saved as it lands), then the request itself under the row's idempotency key. */
export function requestHandler(auth: AuthManager): Handler {
  return async (payload, ctx) => {
    const q = payload as QueuedRequest;
    const photos = q.photos.map((p) => ({ ...p }));
    for (const photo of photos) {
      if (photo.mediaId) continue;
      photo.mediaId = (
        await uploadPhoto(auth, photo.uri, 'request_photo', photo.mime, {
          pendingId: photo.pendingId,
          remember: async (id) => { photo.pendingId = id; await ctx.save({ ...q, photos }); },
        })
      ).id;
      delete photo.pendingId;
      await ctx.save({ ...q, photos });
    }
    const ids = photos.map((p) => p.mediaId).filter((id): id is string => !!id);
    await call(
      auth.client.POST('/v1/requests', { params: { header: { 'Idempotency-Key': ctx.key }, query: { lang: q.lang } }, body: toBody(q.draft, ids) }),
    );
  };
}

export function chatHandler(auth: AuthManager): Handler {
  return async (payload) => {
    const q = payload as QueuedChat;
    await conversationApi(auth.client, q.side, q.lang).send(q.conversationId, q.message);
  };
}

export const buildHandlers = (auth: AuthManager): Record<string, Handler> => ({
  [REQUEST_KIND]: requestHandler(auth),
  [CHAT_KIND]: chatHandler(auth),
});
