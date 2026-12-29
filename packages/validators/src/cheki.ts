/** Checklist outcome rules (ADR-0041). Mirrors backend `inspections/service/pure.py`; both are
 *  tested against `fixtures/cheki.json`. The server's answer is the one that counts. */
export type ChekiAnswer = 'pass' | 'fail' | 'na';

export function outcome(
  items: readonly { key: string; critical: boolean }[],
  answers: Readonly<Record<string, ChekiAnswer>>,
  identityMatch: boolean,
): { grade: 'a' | 'b' | 'c' | 'd'; result: 'pass' | 'attention' | 'fail' } {
  const failed = items.filter((i) => answers[i.key] === 'fail');
  const skipped = items.filter((i) => answers[i.key] === 'na').length;
  let grade: 'a' | 'b' | 'c' | 'd' = 'a';
  let result: 'pass' | 'attention' | 'fail' = 'pass';
  if (failed.some((i) => i.critical) || failed.length >= 3) [grade, result] = ['d', 'fail'];
  else if (failed.length) [grade, result] = [failed.length === 1 ? 'b' : 'c', 'attention'];
  if (skipped * 2 > items.length && result === 'pass') [grade, result] = ['b', 'attention'];
  if (!identityMatch) result = 'fail';
  return { grade, result };
}
