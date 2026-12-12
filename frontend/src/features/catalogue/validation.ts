import type { components } from '@rekebo/api-client';

export type Template = components['schemas']['TemplateOut'];
export type ItemOut = components['schemas']['ItemOut'];
export type TemplateField = components['schemas']['TemplateFieldOut'];

export const MAX_ANSWER = 60; // server limit
export const MAX_ITEM_PHOTOS = 5;

/**
 * Mirror of the server's template-answer rules (backend `create_from_template`): required fields,
 * select options, 60-char limit. Returns `{ fieldKey: problemCode }` — empty when valid. The server
 * still decides; this only saves a round-trip on a slow connection.
 */
export function validateAnswers(fields: readonly TemplateField[], answers: Record<string, string>): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const f of fields) {
    const v = (answers[f.key] ?? '').split(/\s+/).filter(Boolean).join(' ');
    if (!v) {
      if (f.required) errors[f.key] = 'field.required';
      continue;
    }
    if (f.kind === 'select' && f.options && !f.options.includes(v)) errors[f.key] = 'field.invalid_option';
    else if (v.length > MAX_ANSWER) errors[f.key] = 'field.too_long';
  }
  return errors;
}

/** Live title preview from the template pattern, like the server renders it. */
export function previewTitle(pattern: string, answers: Record<string, string>): string {
  const text = pattern.replace(/\{(\w+)\}/g, (_, k: string) => (answers[k] ?? '').trim());
  return text.replace(/\(\s*[^)\w]*\)/g, '').split(/\s+/).filter(Boolean).join(' ').replace(/^[\s—-]+|[\s—-]+$/g, '');
}

export interface PriceInput { min: string; max: string }

/** Parse "12 000" / "12,000" → integer RWF; null for blank; NaN-safe → 'invalid'. */
export function parsePrice(v: string): number | null | 'invalid' {
  const s = v.replace(/[\s,]/g, '');
  if (!s) return null;
  if (!/^\d{1,10}$/.test(s)) return 'invalid';
  const n = Number(s);
  return n > 1_000_000_000 ? 'invalid' : n;
}

export function validatePrices(p: PriceInput): { min: number | null; max: number | null; error: 'invalid' | 'order' | null } {
  const min = parsePrice(p.min);
  const max = parsePrice(p.max);
  if (min === 'invalid' || max === 'invalid') return { min: null, max: null, error: 'invalid' };
  if (min !== null && max !== null && min > max) return { min, max, error: 'order' };
  return { min, max, error: null };
}

export interface ItemDraft {
  type: 'service' | 'product' | 'part' | 'device';
  categoryId: string;
  title: string;
  description: string;
  grade: string;
  price: PriceInput;
  stock: string;
  status: 'draft' | 'active';
  attributes: { key: string; value: string }[];
}

export const emptyDraft = (): ItemDraft => ({ type: 'service', categoryId: '', title: '', description: '', grade: '', price: { min: '', max: '' }, stock: '', status: 'active', attributes: [] });

export function validateDraft(d: ItemDraft): Record<string, string> {
  const e: Record<string, string> = {};
  if (d.title.trim().length < 3) e['title'] = 'field.required';
  if (!d.categoryId) e['categoryId'] = 'field.required';
  if (validatePrices(d.price).error) e['price'] = 'invalid';
  if (d.stock.trim() && !/^\d{1,6}$/.test(d.stock.trim())) e['stock'] = 'invalid';
  return e;
}

/** Services have no grade or stock on the server; only send what applies. */
export function draftToBody(d: ItemDraft, photoIds: string[], lang: 'rw' | 'en' | 'fr') {
  const p = validatePrices(d.price);
  const attrs = Object.fromEntries(d.attributes.filter((a) => a.key.trim() && a.value.trim()).map((a) => [a.key.trim(), a.value.trim()]));
  const physical = d.type !== 'service';
  return {
    type: d.type, category_id: d.categoryId, title: d.title.trim(), description: d.description.trim() || null, lang,
    price_min: p.min, price_max: p.max,
    grade: physical && d.grade ? (d.grade as 'new') : null,
    stock: physical && d.stock.trim() ? Number(d.stock) : null,
    status: d.status, photo_media_ids: photoIds, attributes: attrs,
  };
}
