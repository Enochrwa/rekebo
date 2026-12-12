import { relativeTime } from '@rekebo/i18n';

export type Freshness = 'fresh' | 'ok' | 'stale';

export interface FreshnessInfo {
  /** i18n key under `freshness.` */
  key: `freshness.${Freshness}`;
  values: { when: string };
  tone: 'good' | 'neutral' | 'warn';
}

/**
 * How current a price is, in words a customer understands. The server decides the bucket
 * (fresh / ok / stale); we only add "when" so the label stays honest about the actual date.
 */
export function freshnessInfo(freshness: Freshness, lastConfirmedAt: string | null | undefined, now: Date, locale: string): FreshnessInfo {
  const when = lastConfirmedAt ? relativeTime(lastConfirmedAt, now, locale) : '';
  const tone = freshness === 'fresh' ? 'good' : freshness === 'stale' ? 'warn' : 'neutral';
  return { key: `freshness.${freshness}`, values: { when }, tone };
}

export const freshnessClass: Record<FreshnessInfo['tone'], string> = {
  good: 'bg-leaf-50 text-leaf-900',
  neutral: 'bg-gray-100 text-gray-700',
  warn: 'bg-gold-50 text-gray-900 border border-gold-500',
};
