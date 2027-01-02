import type { HTMLAttributes } from 'react';

export type BadgeTone = 'plain' | 'good' | 'sun' | 'solid' | 'outline';

export function Badge({ tone = 'plain', className = '', ...rest }: HTMLAttributes<HTMLSpanElement> & { tone?: BadgeTone }) {
  return <span {...rest} className={`rk-badge ${tone === 'plain' ? '' : `rk-badge-${tone}`} ${className}`} />;
}

const TIER_TONE: Record<string, BadgeTone> = { none: 'outline', basic: 'plain', verified: 'good', trusted: 'sun' };

/** The verification level, always in words. */
export function TierBadge({ tier, t }: { tier: string; t: (key: string) => string }) {
  return <Badge tone={TIER_TONE[tier] ?? 'outline'}>{t(`duka.tier.${tier}`)}</Badge>;
}
