// Fails when a key exists in one language but not the others; reports untranslated rw strings.
import { readFileSync } from 'node:fs';

type Tree = { [k: string]: string | Tree };
const load = (l: string): Tree =>
  JSON.parse(readFileSync(new URL(`../src/messages/${l}.json`, import.meta.url), 'utf8'));
export function flatten(t: Tree, prefix = ''): Record<string, string> {
  return Object.entries(t).reduce<Record<string, string>>((acc, [k, v]) => {
    const key = prefix ? `${prefix}.${k}` : k;
    return typeof v === 'string' ? { ...acc, [key]: v } : { ...acc, ...flatten(v, key) };
  }, {});
}
// A key segment containing a dot can never be reached by the dotted-path lookup (it echoes the key).
export function dottedSegments(t: Tree, prefix = ''): string[] {
  return Object.entries(t).flatMap(([k, v]) => {
    const here = k.includes('.') ? [prefix + k] : [];
    return typeof v === 'string' ? here : [...here, ...dottedSegments(v, `${prefix}${k}/`)];
  });
}
export function parity(locales = ['rw', 'en', 'fr']) {
  const flat = Object.fromEntries(locales.map((l) => [l, flatten(load(l))]));
  const all = new Set(locales.flatMap((l) => Object.keys(flat[l]!)));
  const missing: string[] = [];
  for (const l of locales) for (const k of all) if (!(k in flat[l]!)) missing.push(`${l}: ${k}`);
  const rwTodo = Object.values(flat['rw']!).filter((v) => v.startsWith('[rw-todo]')).length;
  return { missing, rwTodo, total: all.size };
}
if (process.argv[1]?.endsWith('check-parity.ts')) {
  const { missing, rwTodo, total } = parity();
  const dotted = dottedSegments(load('en'));
  if (dotted.length) {
    console.error('Message keys must not contain dots:\n' + dotted.join('\n'));
    process.exit(1);
  }
  console.log(`keys: ${total}; rw awaiting native copywriter: ${rwTodo}`);
  if (missing.length) {
    console.error('Missing keys:\n' + missing.join('\n'));
    process.exit(1);
  }
}
