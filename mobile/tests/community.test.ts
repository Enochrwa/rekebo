import { noticePath } from '@/features/requests/model';
import { safePath } from '@/lib/push/paths';

test('community notices and pushes open screens the app knows', () => {
  for (const [kind, want] of [
    ['community.story_request', '/community'],
    ['community.answer', '/community'],
    ['community.question_for_shop', '/biz/b1/community'],
    ['community.report_closed', '/notices'],
  ] as const) {
    expect(noticePath(kind, { business_id: 'b1' })).toBe(want);
    expect(safePath(want)).toBe(want);
  }
  expect(safePath('/stories/abc')).toBe('/stories/abc');
});
