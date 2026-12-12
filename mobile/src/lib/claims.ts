import type { components } from '@rekebo/api-client';
import type { AuthManager } from '@rekebo/api-client';
import { call } from './call';

export type Claim = components['schemas']['ClaimOut'];
export type ClaimDecision = 'accept' | 'decline';

/** Claims still open at `now`, soonest-to-expire first. The server also hides expired ones; this guards stale caches. */
export function openClaims(claims: Claim[], now: Date): Claim[] {
  return claims
    .filter((c) => new Date(c.expires_at).getTime() > now.getTime())
    .sort((a, b) => new Date(a.expires_at).getTime() - new Date(b.expires_at).getTime());
}

/** Whole days left, rounded up (a claim that expires in 3 hours still has "1 day"). */
export function daysLeft(claim: Claim, now: Date): number {
  return Math.max(0, Math.ceil((new Date(claim.expires_at).getTime() - now.getTime()) / 86_400_000));
}

/** Send the owner's decision; resolves to the id of the shop they now own when accepting. */
export async function decideClaim(auth: AuthManager, claimId: string, decision: ClaimDecision): Promise<string | null> {
  const params = { path: { claim_id: claimId } };
  if (decision === 'accept') {
    const out = await call(auth.client.POST('/v1/me/claims/{claim_id}/accept', { params }));
    return out['business_id'] ?? Object.values(out)[0] ?? null;
  }
  await call(auth.client.POST('/v1/me/claims/{claim_id}/decline', { params }));
  return null;
}
