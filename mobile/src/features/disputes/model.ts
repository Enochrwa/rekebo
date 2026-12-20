import type { components } from '@rekebo/api-client';

export type Dispute = components['schemas']['DisputeOut'];
export type DisputeSummary = components['schemas']['DisputeSummaryOut'];

export const CUSTOMER_REASONS = ['not_repaired', 'new_fault', 'wrong_part', 'price_differs', 'warranty_refused', 'late', 'data_lost', 'other'] as const;
export const SHOP_REASONS = ['not_collected', 'refused_agreed_price', 'false_claim', 'abuse', 'other'] as const;
export const CUSTOMER_WANTS = ['redo', 'refund', 'partial_refund', 'apology', 'other'] as const;
export const SHOP_WANTS = ['collect', 'apology', 'other'] as const;

export type CaseAction = 'respond' | 'messages' | 'withdraw' | 'mediation' | 'proposal';

/** One actor's way to read and move a case; the screen is the same for the customer and the shop. */
export interface CaseApi {
  load: () => Promise<Dispute>;
  act: (action: CaseAction, body?: Record<string, unknown>) => Promise<Dispute>;
}

export interface LooseClient {
  GET: (path: string, init?: Record<string, unknown>) => Promise<{ data?: unknown; error?: unknown; response: Response }>;
  POST: (path: string, init?: Record<string, unknown>) => Promise<{ data?: unknown; error?: unknown; response: Response }>;
}
export const loose = (client: unknown): LooseClient => client as LooseClient;

export const dayLabel = (iso: string | null | undefined): string =>
  iso ? new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' }).format(new Date(iso)) : '';
export const timeLabel = (iso: string): string =>
  new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(new Date(iso));

export const needsAnswer = (d: Pick<DisputeSummary, 'needs_my_answer'>): boolean => d.needs_my_answer;
