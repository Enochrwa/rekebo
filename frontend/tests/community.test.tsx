import { describe, expect, it } from 'vitest';
import { navEntries } from '@/features/nav/app-nav';
import { subjectHref } from '@/features/community/api';

describe('community (S31)', () => {
  it('offers stories and my community only while the feature is on', () => {
    const keys = (social: boolean) => navEntries([], true, 0, 0, 0, social).map((e) => e.key);
    expect(keys(true)).toEqual(expect.arrayContaining(['stories', 'community']));
    expect(keys(false)).not.toContain('stories');
  });

  it('links a saved post to its shop, since posts have no page of their own', () => {
    expect(subjectHref('post', 'p1', 'akim')).toBe('/akim?tab=posts#post-p1');
    expect(subjectHref('story', 's1')).toBe('/stories/s1');
    expect(subjectHref('arrival', 'a1')).toBe('/arrivals/a1');
  });
});
