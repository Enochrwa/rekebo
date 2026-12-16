import { Linking } from 'react-native';
import { apiBaseUrl } from '@/lib/api';

/** Statuses in the order a repair normally moves through them. */
export const FLOW = ['quote_approved', 'received', 'diagnosed', 'repaired', 'tested', 'ready', 'collected'] as const;
export const STAGES = ['received', 'diagnosed', 'parts', 'repaired', 'tested', 'handover'] as const;
export const CANCEL_REASONS = ['customer_declined', 'cannot_repair', 'part_unavailable', 'no_show', 'other'] as const;
export const REPORT_REASONS = ['abuse', 'false_information', 'not_a_customer', 'personal_data', 'spam', 'scam', 'other'] as const;

/** 0..1 for the progress bar; parts_ordered sits between diagnosed and repaired, cancelled is empty. */
export function progress(status: string): number {
  if (status === 'cancelled') return 0;
  const s = status === 'parts_ordered' ? 'diagnosed' : status;
  const i = FLOW.indexOf(s as (typeof FLOW)[number]);
  return i < 0 ? 0 : i / (FLOW.length - 1);
}

/** The one forward move to offer first: the first allowed step that is not a cancel. */
export function primaryStep(next: readonly string[]): string | null {
  const order = ['received', 'diagnosed', 'repaired', 'tested', 'ready'];
  return order.find((s) => next.includes(s)) ?? next.find((s) => s !== 'cancelled') ?? null;
}

export const canCancel = (next: readonly string[]): boolean => next.includes('cancelled');

/** The warranty page the QR opens: a public, server-rendered page. */
export function warrantyUrl(code: string): string {
  const base = (process.env.EXPO_PUBLIC_WEB_URL ?? apiBaseUrl()).replace(/\/$/, '');
  return `${base}/w/${encodeURIComponent(code)}`;
}
export const openWarranty = (code: string): Promise<void> => Linking.openURL(warrantyUrl(code));

export const SHOP_NOTICE_KINDS = ['ticket.opened', 'ticket.cancelled_by_customer', 'ticket.collected'];

export function ticketNoticePath(kind: string, params: Record<string, unknown>): string | null {
  if (kind === 'review.created' && params['business_id']) return `/biz/${String(params['business_id'])}/reviews`;
  if (SHOP_NOTICE_KINDS.includes(kind) && params['business_id'] && params['ticket_id']) {
    return `/biz/${String(params['business_id'])}/repair?ticketId=${String(params['ticket_id'])}`;
  }
  return null;
}
