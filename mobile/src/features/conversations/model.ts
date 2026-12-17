import type { components } from '@rekebo/api-client';

export type Conversation = components['schemas']['ConversationOut'];
export type Message = components['schemas']['MessageOut'];
export type ReportReason = components['schemas']['MessageReportIn']['reason'];
export const REPORT_REASONS = ['abuse', 'personal_data', 'spam', 'scam', 'other'] as const satisfies readonly ReportReason[];
export const MAX_PHOTOS = 3;
export const MAX_BODY = 1000;

export interface Outgoing {
  /** Idempotency key: a retry on a bad connection can never post twice. */
  key: string;
  body?: string;
  quickReply?: string;
  photoIds: string[];
}

/** `businessId` set = the shop's side; absent = the signed-in customer. */
export interface Side {
  businessId?: string;
}

/** A Rwandan mobile number typed into a message: warn before the sender gives theirs away. */
export const looksLikePhone = (text: string): boolean => /(?:\+?250[\s.-]?|\b0)7[2389](?:[\s.-]?\d){7}\b/.test(text);

export const threadPath = (side: Side, id: string): string => (side.businessId ? `/biz/${side.businessId}/messages/${id}` : `/messages/${id}`);

/** Pages arrive newest first and can overlap between polls; the screen reads oldest first. */
export const inOrder = (pages: { items: Message[] }[]): Message[] =>
  [...new Map(pages.flatMap((p) => p.items).map((m) => [m.id, m])).values()].sort((a, b) => a.seq - b.seq);
