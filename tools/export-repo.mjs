#!/usr/bin/env node
// Assembles one app as a self-contained repository.
//   node tools/export-repo.mjs <backend|frontend|mobile> <empty destination>
// Only git-tracked files are copied, so .env files, keys and build output never leave.
import { execFileSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const [app, target] = process.argv.slice(2);
const die = (m) => { console.error(m); process.exit(1); };
if (!['backend', 'frontend', 'mobile'].includes(app) || !target) die('usage: export-repo.mjs <backend|frontend|mobile> <destination>');
const out = resolve(target);
if (out.startsWith(root + '/')) die('destination must be outside the monorepo');
if (existsSync(out) && readdirSync(out).some((f) => f !== '.git')) die('destination must be empty (a fresh git repository is fine)');

function copy(from, to = from) {
  const files = execFileSync('git', ['ls-files', '-z', '--', from], { cwd: root, encoding: 'utf8' }).split('\0').filter(Boolean);
  for (const file of files) {
    const rest = file === from ? '' : file.slice(from.length + 1);
    const dest = join(out, to, rest);
    mkdirSync(dirname(dest), { recursive: true });
    cpSync(join(root, file), dest);
  }
}
const edit = (file, find, replace) => {
  const path = join(out, file);
  const text = readFileSync(path, 'utf8');
  if (!text.includes(find)) die(`export: "${find}" not found in ${file}; update tools/export-repo.mjs`);
  writeFileSync(path, text.replaceAll(find, replace));
};

copy(app, '.');
if (app === 'backend') {
  copy('infra');
  copy('docs');
  copy('packages/validators/fixtures', 'contract/fixtures');
} else {
  const packages = ['api-client', 'config', 'design-tokens', 'i18n', 'validators'];
  for (const name of packages) copy(`packages/${name}`);
  copy('backend/openapi/openapi.json', 'contract/openapi.json');
  copy('backend/app/modules/businesses/reserved_slugs.txt', 'contract/reserved_slugs.txt');
  edit('packages/api-client/package.json', '../../backend/openapi/openapi.json', '../../contract/openapi.json');
  edit('packages/validators/scripts/sync-reserved-slugs.ts', '../../../backend/app/modules/businesses/reserved_slugs.txt', '../../../contract/reserved_slugs.txt');
  copy('.npmrc');
  writeFileSync(join(out, 'pnpm-workspace.yaml'), 'packages:\n  - packages/*\n');

  const rootPkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
  const pkg = JSON.parse(readFileSync(join(out, 'package.json'), 'utf8'));
  pkg.name = app === 'frontend' ? 'rekebo-web' : 'rekebo-mobile';
  pkg.packageManager = rootPkg.packageManager;
  pkg.engines = rootPkg.engines;
  // Security overrides apply to the standalone repository too (S25-07).
  if (rootPkg.pnpm?.overrides) pkg.pnpm = { ...pkg.pnpm, overrides: rootPkg.pnpm.overrides };
  pkg.devDependencies.prettier = rootPkg.devDependencies.prettier;
  writeFileSync(join(out, 'package.json'), JSON.stringify(pkg, null, 2) + '\n');

  // Keep the monorepo's resolved versions: re-key this app's importer as the root, then let pnpm prune.
  const lock = readFileSync(join(root, 'pnpm-lock.yaml'), 'utf8');
  const start = lock.indexOf('\nimporters:\n') + '\nimporters:\n'.length;
  const end = lock.indexOf('\npackages:\n', start);
  const blocks = lock.slice(start, end).split(/\n(?=  \S)/).map((b) => b.replace(/^\n+|\n+$/g, ''));
  const mine = blocks
    .filter((b) => b.startsWith(`  ${app}:`) || /^  packages\/(api-client|config|design-tokens|i18n|validators):/.test(b))
    .map((b) => (b.startsWith(`  ${app}:`) ? b.replace(`  ${app}:`, '  .:').replaceAll('link:../packages/', 'link:packages/') : b));
  writeFileSync(join(out, 'pnpm-lock.yaml'), `${lock.slice(0, start)}\n${mine.join('\n\n')}\n${lock.slice(end)}`);
  execFileSync('pnpm', ['install', '--lockfile-only', '--prefer-offline'], { cwd: out, stdio: 'inherit' });
}
console.log(`exported ${app} to ${out}`);
