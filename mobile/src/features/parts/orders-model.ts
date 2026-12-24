/** Pure rules for part requests on the phone (no React, so they are unit-tested). */

export const whole = (v: string) => Number(v.replace(/\D/g, ''));
export const MAX_PICKED = 5;

export interface OrderDraft {
  categoryId: string;
  modelId: string | undefined;
  partIds: string[];
  title: string;
  quantity: string;
  maxPrice: string;
  note: string;
}

export const validOrder = (d: OrderDraft): boolean =>
  !!d.categoryId && d.title.trim().length >= 3 && whole(d.quantity) >= 1 && whole(d.quantity) <= 20;

export const toOrder = (d: OrderDraft) => ({
  category_id: d.categoryId,
  ...(d.modelId ? { model_id: d.modelId } : {}),
  title: d.title.trim(),
  quantity: whole(d.quantity),
  ...(whole(d.maxPrice) ? { max_price: whole(d.maxPrice) } : {}),
  note: d.note.trim(),
  part_ids: d.partIds,
});

/** Tick or untick a listing: one per supplier, five at most. */
export function togglePick<P extends { id: string; supplier: { business_id: string } }>(picked: P[], part: P): P[] {
  if (picked.some((x) => x.id === part.id)) return picked.filter((x) => x.id !== part.id);
  return [...picked.filter((x) => x.supplier.business_id !== part.supplier.business_id), part].slice(0, MAX_PICKED);
}
