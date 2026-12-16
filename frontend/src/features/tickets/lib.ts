import type { components } from '@rekebo/api-client';

export type Ticket = components['schemas']['TicketOut'];
export type TicketSummary = components['schemas']['TicketSummaryOut'];
export type TicketStatus = Ticket['status'];
export type Stage = components['schemas']['EvidenceOut']['stage'];
export type CancelReason = NonNullable<components['schemas']['TransitionIn']['cancel_reason']>;

export const STAGES: readonly Stage[] = ['received', 'diagnosed', 'parts', 'repaired', 'tested', 'handover'];
export const CANCEL_REASONS: readonly CancelReason[] = ['customer_declined', 'cannot_repair', 'part_unavailable', 'no_show', 'other'];
/** The happy path, used for the progress bar. `parts_ordered` is optional, so it is not a step. */
export const PROGRESS: readonly TicketStatus[] = ['quote_approved', 'received', 'diagnosed', 'repaired', 'tested', 'ready', 'collected'];

/** 0..1 along the happy path; cancelled tickets have no progress. */
export function progress(status: TicketStatus): number {
  if (status === 'cancelled') return 0;
  const at = status === 'parts_ordered' ? PROGRESS.indexOf('diagnosed') : PROGRESS.indexOf(status);
  return at < 0 ? 0 : at / (PROGRESS.length - 1);
}

/** A shop sees "mark ready" as the primary action once the phone is tested; otherwise the first step. */
export function primaryStep(next: readonly string[]): string | null {
  const forward = next.filter((s) => s !== 'cancelled');
  return forward.includes('ready') ? 'ready' : (forward[0] ?? null);
}

export const isFinal = (s: TicketStatus) => s === 'collected' || s === 'cancelled';

/** The photo stage that matches a status, so the camera defaults to the right label. */
export function stageFor(status: TicketStatus): Stage {
  switch (status) {
    case 'quote_approved': case 'received': return 'received';
    case 'diagnosed': return 'diagnosed';
    case 'parts_ordered': return 'parts';
    case 'repaired': return 'repaired';
    case 'tested': return 'tested';
    default: return 'handover';
  }
}

export const dateLabel = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleDateString() : '');
