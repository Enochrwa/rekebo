import type { components } from '@rekebo/api-client';

export type Template = components['schemas']['TemplateOut'];
export type TemplateField = components['schemas']['TemplateFieldOut'];
export type FieldProblem = 'required' | 'invalid_option' | 'too_long';

const MAX_ANSWER = 60; // server limit per answer

export const tidy = (s: string): string => s.replace(/\s+/g, ' ').trim();

/** Per-field problems; an empty object means the answers can be sent. Mirrors the server's rules. */
export function validateAnswers(fields: TemplateField[], answers: Record<string, string>): Record<string, FieldProblem> {
  const problems: Record<string, FieldProblem> = {};
  for (const f of fields) {
    const v = tidy(answers[f.key] ?? '');
    if (!v) {
      if (f.required) problems[f.key] = 'required';
    } else if (f.kind === 'select' && f.options && !f.options.includes(v)) {
      problems[f.key] = 'invalid_option';
    } else if (v.length > MAX_ANSWER) {
      problems[f.key] = 'too_long';
    }
  }
  return problems;
}

/** Only known keys, tidied, empty answers dropped (the server rejects unknown keys). */
export function cleanAnswers(fields: TemplateField[], answers: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const f of fields) {
    const v = tidy(answers[f.key] ?? '');
    if (v) out[f.key] = v;
  }
  return out;
}

/** Live title preview using the same `{key}` filling the server does (tidy-ups included). */
export function previewTitle(pattern: string, answers: Record<string, string>): string {
  const filled = pattern.replace(/\{(\w+)\}/g, (_, k: string) => tidy(answers[k] ?? ''));
  return tidy(filled.replace(/\(\s*[^)\w]*\)/g, '')).replace(/^[\s—-]+|[\s—-]+$/g, '');
}

export type PriceProblem = 'min_required' | 'max_below_min' | 'not_a_number';

/** Whole-franc prices typed by hand: "5 000", "5,000" and "5000" are all 5000. */
export function parsePrice(text: string): number | null | typeof Number.NaN {
  const t = text.replace(/[\s,.]/g, '');
  if (!t) return null;
  return /^\d{1,9}$/.test(t) ? Number(t) : Number.NaN;
}

export function validatePrices(minText: string, maxText: string): {
  price_min: number | null;
  price_max: number | null;
  problems: { price_min?: PriceProblem; price_max?: PriceProblem };
} {
  const min = parsePrice(minText);
  const max = parsePrice(maxText);
  const problems: { price_min?: PriceProblem; price_max?: PriceProblem } = {};
  if (Number.isNaN(min)) problems.price_min = 'not_a_number';
  if (Number.isNaN(max)) problems.price_max = 'not_a_number';
  if (!problems.price_min && !problems.price_max) {
    if (max !== null && min === null) problems.price_min = 'min_required';
    else if (max !== null && min !== null && max < min) problems.price_max = 'max_below_min';
  }
  return { price_min: Number.isNaN(min) ? null : min, price_max: Number.isNaN(max) ? null : max, problems };
}

/** Services have no stock count; goods may. Empty = unknown. */
export function parseStock(text: string): number | null | typeof Number.NaN {
  const t = text.trim();
  if (!t) return null;
  return /^\d{1,6}$/.test(t) ? Number(t) : Number.NaN;
}

/** Shop link suggestion from a name: "Kigali Phone Fix!" → "kigali-phone-fix" (3–32 chars, a–z 0–9 -). */
export function slugify(name: string): string {
  const s = name
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 32)
    .replace(/-+$/g, '');
  return s;
}
