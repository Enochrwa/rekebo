import { test } from 'node:test';
import assert from 'node:assert/strict';
import { check } from './check-commit-msg.mjs';

test('accepts conventional commits', () => {
  for (const ok of ['feat: add x', 'fix(api): handle 409', 'feat(identity)!: drop legacy', 'docs(adr): 0017',
    'chore(deps): bump', 'Merge pull request #4 from a/b', 'Revert "feat: x"']) assert.equal(check(ok), null, ok);
});
test('ignores the synthetic merge commit GitHub checks out for pull_request runs', () => {
  const head = '1062670fe40fccb1c99c8e3e82c3485068edd2d6';
  const base = '2125f42238f6c33c067e73830369491b7a9b2187';
  assert.equal(check(`Merge ${head} into ${base}`), null);
  assert.ok(check('Merge my homemade stuff into main'), 'a hand-written merge-looking subject is still checked');
  assert.ok(check(`Merge ${head} into ${base} extra words`));
});
test('rejects the rest', () => {
  for (const bad of ['update stuff', 'Feat: x', 'feat:x', 'feat(): x', 'wip', 'feat: ' + 'x'.repeat(120)]) assert.ok(check(bad), bad);
});

test('an uppercase scope is rejected and the message says why', () => {
  assert.match(check('feat(S5): quotes'), /scope in lowercase/);
  assert.equal(check('feat(s5): quotes'), null);
});
