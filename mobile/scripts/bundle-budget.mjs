#!/usr/bin/env node
// S10-04: fail when the Android JS bundle grows past the budget (cheap phones pay for every KB at start-up).
// Usage: node scripts/bundle-budget.mjs [--budget-kb 4800] [--no-export]
import { execSync } from 'node:child_process';
import { existsSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';

const arg = (n, d) => { const i = process.argv.indexOf(n); return i > -1 ? process.argv[i + 1] : d; };
const budgetKb = Number(arg('--budget-kb', '4800'));
const out = 'dist';
if (!process.argv.includes('--no-export')) {
  execSync(`npx expo export --platform android --output-dir ${out}`, { stdio: 'inherit' });
}
const dir = join(out, '_expo', 'static', 'js', 'android');
if (!existsSync(dir)) { console.error(`no bundle in ${dir}`); process.exit(2); }
const files = readdirSync(dir).filter((f) => f.endsWith('.hbc') || f.endsWith('.js'));
const total = files.reduce((n, f) => n + statSync(join(dir, f)).size, 0) / 1024;
console.warn(`android JS bundle: ${total.toFixed(0)} KB (budget ${budgetKb} KB)`);
if (total > budgetKb) { console.error('over budget: look at what was added before raising the number'); process.exit(1); }
