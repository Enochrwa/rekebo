import type { components } from '@rekebo/api-client';

export type Dispute = components['schemas']['DisputeOut'];
export type DisputeSummary = components['schemas']['DisputeSummaryOut'];
export type StaffDispute = components['schemas']['StaffDisputeOut'];

export const CUSTOMER_REASONS = ['not_repaired', 'new_fault', 'wrong_part', 'price_differs', 'warranty_refused', 'late', 'data_lost', 'other'] as const;
export const SHOP_REASONS = ['not_collected', 'refused_agreed_price', 'false_claim', 'abuse', 'other'] as const;
export const CUSTOMER_WANTS = ['redo', 'refund', 'partial_refund', 'apology', 'other'] as const;
export const SHOP_WANTS = ['collect', 'apology', 'other'] as const;
export const PROPOSALS = ['customer_favoured', 'shop_favoured', 'shared'] as const;

export type CaseAction = 'respond' | 'messages' | 'withdraw' | 'mediation' | 'proposal';

/** How one actor (customer, guest, shop) reads and moves a case. The screen is the same for all. */
export interface CaseApi {
  load: () => Promise<Dispute>;
  act: (action: CaseAction, body?: Record<string, unknown>) => Promise<Dispute>;
}

export interface LooseResult { data?: unknown; error?: unknown; response: Response }
export interface LooseClient {
  GET: (path: string, init?: Record<string, unknown>) => Promise<LooseResult>;
  POST: (path: string, init?: Record<string, unknown>) => Promise<LooseResult>;
  PUT: (path: string, init?: Record<string, unknown>) => Promise<LooseResult>;
  DELETE: (path: string, init?: Record<string, unknown>) => Promise<LooseResult>;
}

export const loose = (client: unknown): LooseClient => client as LooseClient;

export const dayLabel = (iso: string | null | undefined): string =>
  iso ? new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' }).format(new Date(iso)) : '';
export const timeLabel = (iso: string): string =>
  new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(new Date(iso));
