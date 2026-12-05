/** Suggest a shop address from its name: "Café Mugisha — Kigali!" → "cafe-mugisha-kigali". */
export function slugify(name: string): string {
  const s = name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 32)
    .replace(/-+$/g, '');
  return s.length >= 3 ? s : '';
}

export const SLUG_RE = /^[a-z0-9]+(-[a-z0-9]+)*$/;

/** i18n key for a `slug-check` reason (`slug.reserved` → `wizard.basics.slugErrors.reserved`). */
export function slugErrorKey(reason: string | null | undefined): string {
  const code = (reason ?? '').replace(/^slug\./, '');
  return `wizard.basics.slugErrors.${['length', 'format', 'numeric', 'reserved', 'taken'].includes(code) ? code : 'format'}`;
}
