#!/usr/bin/env node
// S10-05: the Play listing must exist in every language and fit Google's limits
// (title 30, short description 80, full description 4000 characters). Run before `eas submit`.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(fileURLToPath(import.meta.url));
const limits = { 'title.txt': 30, 'short_description.txt': 80, 'full_description.txt': 4000 };
const locales = ['en-US', 'rw-RW', 'fr-FR'];
let bad = 0;
for (const loc of locales) {
  for (const [file, max] of Object.entries(limits)) {
    let text = '';
    try { text = readFileSync(join(root, loc, file), 'utf8').trim(); } catch { /* reported below */ }
    if (!text) { console.error(`${loc}/${file}: missing or empty`); bad++; }
    else if ([...text].length > max) { console.error(`${loc}/${file}: ${[...text].length} characters, limit ${max}`); bad++; }
  }
}
if (bad) process.exit(1);
console.warn(`store listing ok for ${locales.join(', ')}`);
