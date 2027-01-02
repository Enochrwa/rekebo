import { safePath } from '@/lib/push/paths';
import { noticePath } from '@/features/requests/model';
import { timeLeft } from '@/features/arrivals/model';

test('an arrival notice and its push open the item', () => {
  const path = noticePath('arrival.price_drop', { arrival_id: 'abc' });
  expect(path).toBe('/arrivals/abc');
  expect(safePath(path)).toBe(path);
  expect(safePath('/arrivals/abc/../../admin')).toBeNull();
});

test('the countdown rounds up to the minute and never goes negative', () => {
  const now = Date.parse('2027-01-01T10:00:00Z');
  expect(timeLeft('2027-01-02T11:30:10Z', now)).toEqual({ days: 1, hours: 1, minutes: 31 });
  expect(timeLeft('2026-12-31T00:00:00Z', now)).toEqual({ days: 0, hours: 0, minutes: 0 });
});
