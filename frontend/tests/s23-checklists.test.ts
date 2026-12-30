import { describe, expect, it } from 'vitest';
import { checklistProblem, newItemKey, type Item } from '@/features/cheki/checklist-rules';

const item = (key: string, critical = false): Item => ({ key, labels: { rw: 'a', en: 'b', fr: 'c' }, critical });

describe('checklist rules', () => {
  it('matches what the server refuses', () => {
    expect(checklistProblem([item('a', true), item('b')])).toBe('count');
    expect(checklistProblem([item('a'), item('b'), item('c')])).toBe('critical');
    expect(checklistProblem([item('a', true), item('b'), { ...item('c'), labels: { rw: ' ', en: 'x', fr: 'y' } }])).toBe('labels');
    expect(checklistProblem([item('a', true), item('b'), item('c')])).toBeNull();
  });
  it('never reuses a key', () => {
    expect(newItemKey([item('item_2'), item('x')])).toBe('item_3');
    expect(newItemKey([item('item_2')])).toBe('item_3');
  });
});
