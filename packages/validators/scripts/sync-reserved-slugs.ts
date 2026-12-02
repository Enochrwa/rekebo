import { readFileSync, writeFileSync } from 'node:fs';
const src = new URL('../../../backend/app/modules/businesses/reserved_slugs.txt', import.meta.url);
const words = [...new Set(readFileSync(src, 'utf8').split('\n').map((l) => l.trim()).filter((l) => l && !l.startsWith('#')))].sort();
writeFileSync(new URL('../src/reserved-slugs.json', import.meta.url), JSON.stringify(words, null, 2) + '\n');
console.log(`wrote ${words.length} reserved slugs`);
