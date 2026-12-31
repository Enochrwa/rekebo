#!/usr/bin/env node
// Standalone repository only (S27-02): brings the API contract up to date from a checkout of the
// backend repository, then `.github/workflows/contract-sync.yml` regenerates and opens a PR.
//   node tools/sync-contract.mjs <path to rekebo-backend>
import { copyFileSync, existsSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

const backend = process.argv[2];
const files = [
  ['openapi/openapi.json', 'contract/openapi.json'],
  ['app/modules/businesses/reserved_slugs.txt', 'contract/reserved_slugs.txt'],
];
if (!backend || !files.every(([from]) => existsSync(join(backend, from)))) {
  console.error('usage: sync-contract.mjs <backend checkout with openapi/openapi.json>');
  process.exit(1);
}
mkdirSync('contract', { recursive: true });
for (const [from, to] of files) copyFileSync(join(backend, from), to);
process.stdout.write('contract updated\n');
