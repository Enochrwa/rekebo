#!/usr/bin/env node
// Conventional Commits gate (working-agreements §Git). No dependencies.
//   node tools/check-commit-msg.mjs .git/COMMIT_EDITMSG     (pre-commit commit-msg hook)
//   node tools/check-commit-msg.mjs --subjects "<subject>\n<subject>"   (CI over a PR range)
import { readFileSync } from 'node:fs';

const TYPES = ['feat', 'fix', 'docs', 'chore', 'refactor', 'test', 'perf', 'build', 'ci', 'revert', 'style'];
const HEADER = new RegExp(`^(${TYPES.join('|')})(\\([a-z0-9][a-z0-9,/._-]*\\))?!?: \\S.{0,98}$`);

export function check(subject) {
  if (/^Merge (branch|pull request|remote-tracking)/.test(subject) || /^Revert "/.test(subject)) return null;
  if (HEADER.test(subject)) return null;
  return `"${subject}" is not a Conventional Commit: type(scope)?: summary — types: ${TYPES.join(', ')}; summary ≤ 100 chars`;
}

export function main(argv) {
  const subjects =
    argv[0] === '--subjects'
      ? (argv[1] ?? '').split('\n')
      : [readFileSync(argv[0], 'utf8').split('\n')[0] ?? ''];
  const errors = subjects.filter((s) => s.trim()).map(check).filter(Boolean);
  errors.forEach((e) => console.error(`✖ ${e}`));
  return errors.length ? 1 : 0;
}

if (process.argv[1]?.endsWith('check-commit-msg.mjs')) process.exit(main(process.argv.slice(2)));
