/** "12,000 RWF", "12,000 – 15,000 RWF" or null when the shop gave no price. */
export function priceRange(min: number | null | undefined, max: number | null | undefined, locale = 'en', currency = 'RWF'): string | null {
  const n = (v: number) => new Intl.NumberFormat(locale === 'rw' ? 'en' : locale, { maximumFractionDigits: 0 }).format(v);
  if (min == null && max == null) return null;
  if (min != null && max != null && min !== max) return `${n(min)} – ${n(max)} ${currency}`;
  return `${n((min ?? max)!)} ${currency}`;
}

/** Metres → "350 m" / "1.2 km" / "12 km". */
export function distanceLabel(meters: number): { value: string; unit: 'm' | 'km' } {
  if (meters < 1000) return { value: String(Math.max(10, Math.round(meters / 10) * 10)), unit: 'm' };
  const km = meters / 1000;
  return { value: km < 10 ? km.toFixed(1) : String(Math.round(km)), unit: 'km' };
}

export type Variants = Record<string, { url: string; width: number; height: number }>;

/** First available image variant from a preference list (variant sets differ by purpose). */
export function pickVariant(variants: Record<string, unknown> | null | undefined, prefer: string[]): Variants[string] | null {
  const v = (variants ?? {}) as Variants;
  for (const name of prefer) if (v[name]) return v[name]!;
  return Object.values(v)[0] ?? null;
}
