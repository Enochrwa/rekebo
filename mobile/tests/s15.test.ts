import { toOrder, togglePick, validOrder, type OrderDraft } from '@/features/parts/orders-model';
import { noticePath } from '@/features/requests/model';
import { safePath } from '@/lib/push/paths';

const draft: OrderDraft = { categoryId: 'c1', modelId: undefined, partIds: [], title: ' Screen ', quantity: '2', maxPrice: '', note: '' };

describe('part requests', () => {
  it('needs a part type, a name and a sensible quantity', () => {
    expect(validOrder(draft)).toBe(true);
    expect(validOrder({ ...draft, categoryId: '' })).toBe(false);
    expect(validOrder({ ...draft, quantity: '30' })).toBe(false);
  });
  it('leaves out an empty price limit', () => {
    expect(toOrder(draft)).toEqual({ category_id: 'c1', title: 'Screen', quantity: 2, note: '', part_ids: [] });
  });
  it('keeps one listing per supplier and five at most', () => {
    const part = (id: string, shop: string) => ({ id, supplier: { business_id: shop } });
    let picked = togglePick([], part('1', 'a'));
    picked = togglePick(picked, part('2', 'a'));
    expect(picked.map((p) => p.id)).toEqual(['2']);
    for (const n of ['b', 'c', 'd', 'e', 'f']) picked = togglePick(picked, part(n, n));
    expect(picked).toHaveLength(5);
    expect(togglePick(picked, part('2', 'a'))).toHaveLength(4);
  });
  it('opens the right screen from an alert and a push', () => {
    expect(noticePath('partreq.new', { business_id: 'b1' })).toBe('/biz/b1/part-asks');
    expect(noticePath('partorder.held', { business_id: 'b1' })).toBe('/biz/b1/part-orders');
    expect(safePath('/biz/b1/part-asks')).toBe('/biz/b1/part-asks');
    expect(safePath('/biz/b1/part-orders')).toBe('/biz/b1/part-orders');
  });
});
