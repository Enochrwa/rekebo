// Performance budgets (S11-05). Run after `next build`:  pnpm budget
//  1. Public shop pages (Pages Router) must ship NO client JavaScript (PRD: <=100 KB gz JS, 2G-safe).
//  2. App Router shared JS (what every signed-in screen downloads first) stays under a gzip ceiling.
//  3. Global CSS stays small.
import { readFileSync, readdirSync, existsSync, statSync } from 'node:fs';
import { gzipSync } from 'node:zlib';
import { join } from 'node:path';

const KB = 1024;
const BUDGET = { sharedJsGz: 190 * KB, cssGz: 30 * KB };
const failures = [];

// 1. every public page opts out of the client runtime
const pagesDir = new URL('../src/pages/', import.meta.url).pathname;
const walk = (dir) => readdirSync(dir).flatMap((f) => {
  const p = join(dir, f);
  return statSync(p).isDirectory() ? walk(p) : [p];
});
for (const file of walk(pagesDir)) {
  if (/_app\.tsx$|_document\.tsx$/.test(file) || !/\.tsx$/.test(file)) continue;
  if (!/unstable_runtimeJS:\s*false/.test(readFileSync(file, 'utf8'))) {
    failures.push(`${file.replace(pagesDir, 'src/pages/')}: public page must export config.unstable_runtimeJS = false`);
  }
}

// 2 + 3. built output
const next = new URL('../.next/', import.meta.url).pathname;
if (!existsSync(join(next, 'build-manifest.json'))) {
  console.error('No build output: run `pnpm build` first');
  process.exit(2);
}
const manifest = JSON.parse(readFileSync(join(next, 'build-manifest.json'), 'utf8'));
const gz = (f) => gzipSync(readFileSync(join(next, f))).length;
const uniq = (a) => [...new Set(a)];
const shared = uniq([...manifest.rootMainFiles, ...manifest.polyfillFiles]).filter((f) => f.endsWith('.js'));
const sharedBytes = shared.reduce((n, f) => n + gz(f), 0);
const cssFiles = uniq(Object.values(manifest.pages).flat()).filter((f) => f.endsWith('.css'));
const cssBytes = cssFiles.reduce((n, f) => n + gz(f), 0);
const row = (name, got, max) => `${name.padEnd(28)} ${(got / KB).toFixed(1).padStart(7)} KB gz  (budget ${(max / KB).toFixed(0)} KB)`;
console.log(row('App Router shared JS', sharedBytes, BUDGET.sharedJsGz));
console.log(row('Global CSS', cssBytes, BUDGET.cssGz));
if (sharedBytes > BUDGET.sharedJsGz) failures.push('shared JS over budget');
if (cssBytes > BUDGET.cssGz) failures.push('CSS over budget');

if (failures.length) {
  console.error('\nBudget failures:\n- ' + failures.join('\n- '));
  process.exit(1);
}
console.log('budgets ok');
