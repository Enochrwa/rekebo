#!/usr/bin/env node
// The per-app copies of shared files must not drift from the originals.
import { readFileSync, readdirSync } from 'node:fs';

const apps = ['backend', 'frontend', 'mobile'];
const shared = ['.editorconfig', '.gitattributes', 'SECURITY.md', 'tools/check-commit-msg.mjs',
  'tools/check-commit-msg.test.mjs', '.github/PULL_REQUEST_TEMPLATE.md'];
const pairs = apps.flatMap((a) => shared.map((f) => [f, `${a}/${f}`]));
pairs.push(...['tools/sync-contract.mjs', '.github/workflows/contract-sync.yml'].map((f) => [`frontend/${f}`, `mobile/${f}`]));
pairs.push(['infra/scripts/db-setup-test.sh', 'backend/scripts/db-setup-test.sh']);
pairs.push([`infra/docker/initdb/${readdirSync('infra/docker/initdb')[0]}`, 'backend/docker/initdb/01-roles.sql']);

const bad = pairs.filter(([a, b]) => readFileSync(a, 'utf8') !== readFileSync(b, 'utf8'));
for (const [a, b] of bad) console.error(`${b} differs from ${a}`);
process.exit(bad.length ? 1 : 0);
