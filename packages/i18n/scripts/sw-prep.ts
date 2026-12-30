// Kiswahili preparation (ADR-0012): `sw` is not a launched language. `pnpm --filter @rekebo/i18n sw`
// writes the strings still missing as a CSV for a translator, the most visible screens first.
import { readFileSync, writeFileSync } from 'node:fs';
import { flatten } from './check-parity.ts';

const load = (l: string) => flatten(JSON.parse(readFileSync(new URL(`../src/messages/${l}.json`, import.meta.url), 'utf8')));
export const FIRST = ['nav.', 'auth.', 'find.', 'request.', 'quotes.', 'tickets.', 'problems.'];

export function status() {
  const en = load('en');
  const sw = load('sw');
  const unknown = Object.keys(sw).filter((k) => !(k in en));
  const places = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();
  const broken = Object.keys(sw).filter((k) => k in en && places(sw[k]!) !== places(en[k]!));
  const rank = (k: string) => { const i = FIRST.findIndex((p) => k.startsWith(p)); return i < 0 ? FIRST.length : i; };
  const missing = Object.keys(en).filter((k) => !(k in sw)).sort((a, b) => rank(a) - rank(b));
  return { en, unknown, broken, missing, total: Object.keys(en).length };
}

/** A CSV cell that a spreadsheet will not run as a formula. */
export const cell = (v: string) => `"${(/^[=+\-@]/.test(v) ? `'${v}` : v).replaceAll('"', '""')}"`;

if (process.argv[1]?.endsWith('sw-prep.ts')) {
  const { en, missing, total } = status();
  writeFileSync('sw-todo.csv', ['key,english,kiswahili', ...missing.map((k) => `${cell(k)},${cell(en[k]!)},`)].join('\n') + '\n');
  console.log(`sw: ${total - missing.length}/${total} translated; wrote sw-todo.csv`);
}
