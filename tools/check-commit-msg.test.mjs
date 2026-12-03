import { test } from 'node:test';
import assert from 'node:assert/strict';
import { check } from './check-commit-msg.mjs';

test('accepts conventional commits', () => {
  for (const ok of ['feat: add x', 'fix(api): handle 409', 'feat(identity)!: drop legacy', 'docs(adr): 0017',
    'chore(deps): bump', 'Merge pull request #4 from a/b', 'Revert "feat: x"']) assert.equal(check(ok), null, ok);
});
test('rejects the rest', () => {
  for (const bad of ['update stuff', 'Feat: x', 'feat:x', 'feat(): x', 'wip', 'feat: ' + 'x'.repeat(120)]) assert.ok(check(bad), bad);
});
