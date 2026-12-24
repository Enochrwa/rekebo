import { describe, expect, it } from 'vitest';
import { noticeHref } from '../src/features/notifications/notices';

describe('part request alerts', () => {
  it('open the right side of a request', () => {
    expect(noticeHref({ kind: 'partreq.new', params: { business_id: 'b1' } })).toBe('/shop/b1/part-asks');
    expect(noticeHref({ kind: 'partorder.held', params: { business_id: 'b1' } })).toBe('/shop/b1/part-orders');
  });
});
