// Writes rw.slim.json: rw.json without the "[rw-todo] …" entries, which only repeat English behind a
// marker. Bundles that are paid for in KB (the Android app) ship this and fall back to English.
import { readFileSync, writeFileSync } from 'node:fs';

type Tree = { [k: string]: string | Tree };

export function slim(tree: Tree): Tree {
  return Object.fromEntries(
    Object.entries(tree).flatMap(([k, v]): [string, string | Tree][] => {
      if (typeof v === 'string') return v.startsWith('[rw-todo]') ? [] : [[k, v]];
      const inner = slim(v);
      return Object.keys(inner).length ? [[k, inner]] : [];
    }),
  );
}

export const source = (): Tree => JSON.parse(readFileSync(new URL('../src/messages/rw.json', import.meta.url), 'utf8'));
export const target = new URL('../src/messages/rw.slim.json', import.meta.url);

if (process.argv[1]?.endsWith('slim-rw.ts')) writeFileSync(target, JSON.stringify(slim(source())) + '\n');
