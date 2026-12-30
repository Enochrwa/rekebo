// Mirrors backend inspections/service/pure.validate_items, so staff see why before the API says no.
export interface Item {
  key: string;
  labels: { rw: string; en: string; fr: string };
  critical: boolean;
}

export type ChecklistProblem = 'count' | 'labels' | 'critical';

export function checklistProblem(items: Item[]): ChecklistProblem | null {
  if (items.length < 3 || items.length > 40) return 'count';
  if (items.some((i) => !i.labels.rw.trim() || !i.labels.en.trim() || !i.labels.fr.trim())) return 'labels';
  return items.some((i) => i.critical) ? null : 'critical';
}

export function newItemKey(items: Item[]): string {
  const used = new Set(items.map((i) => i.key));
  let n = items.length + 1;
  while (used.has(`item_${n}`)) n += 1;
  return `item_${n}`;
}
