import { ApiError, NetworkError, unwrap, type components } from '@rekebo/api-client';

export type LineKind = components['schemas']['LineIn']['kind'];
export type PartGrade = NonNullable<components['schemas']['LineIn']['part_grade']>;
export type CustomerQuote = components['schemas']['CustomerQuoteOut'];
export type ShopQuote = components['schemas']['ShopQuoteOut'];

export const GRADES: readonly PartGrade[] = ['genuine', 'oem', 'aftermarket_a', 'aftermarket_b', 'refurbished', 'used'];
export const KINDS: readonly LineKind[] = ['labour', 'part', 'other'];
export const FACTORS = ['lowest_price', 'best_parts', 'fastest', 'longest_warranty', 'nearest', 'most_trusted'] as const;
export const MAX_LINES = 12;

/** A line as typed in the builder: numbers stay strings until validated, so fields can be empty. */
export type LineDraft = { key: string; kind: LineKind; description: string; grade: PartGrade | ''; quantity: string; unit: string; catalogItemId: string | null };
export type QuoteDraft = { lines: LineDraft[]; warranty: string; hours: string; validDays: string; note: string };

let counter = 0;
export const newLine = (kind: LineKind = 'labour'): LineDraft => ({ key: `l${++counter}`, kind, description: '', grade: '', quantity: '1', unit: '', catalogItemId: null });
export const emptyQuote = (): QuoteDraft => ({ lines: [newLine('labour')], warranty: '30', hours: '24', validDays: '3', note: '' });

const int = (v: string): number => (/^\d+$/.test(v.trim()) ? Number(v.trim()) : NaN);

export const lineTotal = (l: Pick<LineDraft, 'quantity' | 'unit'>): number => {
  const q = int(l.quantity), u = int(l.unit);
  return Number.isNaN(q) || Number.isNaN(u) ? 0 : q * u;
};
export const quoteTotal = (d: QuoteDraft): number => d.lines.reduce((sum, l) => sum + lineTotal(l), 0);

export type DraftProblem = 'needLine' | 'needGrade' | null;
/** What blocks "Send": the server re-checks everything, this only avoids a pointless round trip. */
export function draftProblem(d: QuoteDraft): DraftProblem {
  const priced = d.lines.filter((l) => l.description.trim().length >= 3 && lineTotal(l) > 0);
  if (priced.length === 0 || priced.length !== d.lines.length) return 'needLine';
  if (d.lines.some((l) => l.kind === 'part' && !l.grade)) return 'needGrade';
  if (Number.isNaN(int(d.warranty)) || Number.isNaN(int(d.hours)) || int(d.hours) < 1) return 'needLine';
  return null;
}

export function toBody(d: QuoteDraft) {
  return {
    lines: d.lines.map((l) => ({
      kind: l.kind,
      description: l.description.trim(),
      part_grade: l.kind === 'part' ? (l.grade as PartGrade) : null,
      quantity: int(l.quantity) || 1,
      unit_amount: int(l.unit) || 0,
      catalog_item_id: l.catalogItemId,
    })),
    warranty_days: int(d.warranty) || 0,
    turnaround_hours: int(d.hours) || 1,
    valid_days: int(d.validDays) || 3,
    note: d.note.trim() || null,
  };
}

export function fromShopQuote(q: ShopQuote): QuoteDraft {
  return {
    lines: q.lines.map((l) => ({ key: l.id, kind: l.kind, description: l.description, grade: l.part_grade ?? '', quantity: String(l.quantity), unit: String(l.unit_amount), catalogItemId: l.catalog_item_id ?? null })),
    warranty: String(q.warranty_days),
    hours: String(q.turnaround_hours),
    validDays: String(q.valid_days),
    note: q.note ?? '',
  };
}

/** Hours → "5 h" below two days, otherwise whole days. */
export const duration = (hours: number): { unit: 'hours' | 'days'; n: number } =>
  hours < 48 ? { unit: 'hours', n: hours } : { unit: 'days', n: Math.round(hours / 24) };

export const isOpenQuote = (q: Pick<CustomerQuote, 'status'>): boolean => q.status === 'sent';
export const money = (amount: number, currency = 'RWF'): string => `${new Intl.NumberFormat('en', { maximumFractionDigits: 0 }).format(amount)} ${currency}`;

/** Where a quote alert leads: the shop sees its quote, the customer the request to compare. */
/** Like `call`, but also returns the ETag the next edit must send back in `If-Match`. */
export async function callTagged<T>(request: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<{ data: T; etag: string }> {
  let result;
  try {
    result = await request;
  } catch (e) {
    if (e instanceof ApiError || e instanceof NetworkError) throw e;
    throw new NetworkError(e);
  }
  return { data: unwrap(result), etag: result.response.headers.get('ETag') ?? '' };
}

export const newKey = (): string => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
