/**
 * Trade-in (Sprint 20, ADR-0039): what the owner should do next. Web and mobile share it so the
 * two never disagree about which button to show.
 */
export type OwnerStep = 'waiting' | 'choose' | 'revision' | 'handover' | 'completed' | 'closed';

export interface TradeInLike {
  status: 'open' | 'accepted' | 'completed' | 'cancelled' | 'expired';
  offers: readonly { status: 'offered' | 'accepted' | 'declined' | 'withdrawn'; revised_amount: number | null }[];
}

export function ownerStep(trade: TradeInLike): OwnerStep {
  if (trade.status === 'completed') return 'completed';
  if (trade.status === 'open') return trade.offers.some((o) => o.status === 'offered') ? 'choose' : 'waiting';
  if (trade.status !== 'accepted') return 'closed';
  return trade.offers.some((o) => o.status === 'accepted' && o.revised_amount !== null) ? 'revision' : 'handover';
}
