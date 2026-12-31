import { describe, expect, it } from 'vitest';

import { DISALLOWED } from '@/lib/indexing';
import { alternatesFor, parseLocalised } from '@/lib/locale-routes';

describe('language addresses (S28-02)', () => {
  it('recognises only platform pages', () => {
    expect(parseLocalised('/fr/pricing')).toEqual({ locale: 'fr', path: '/pricing' });
    expect(parseLocalised('/rw')).toEqual({ locale: 'rw', path: '/' });
    expect(parseLocalised('/en/')).toEqual({ locale: 'en', path: '/' });
    expect(parseLocalised('/en/account')).toBeNull();
    expect(parseLocalised('/kigali-fix')).toBeNull();
  });

  it('links every language and an x-default', () => {
    const a = alternatesFor('https://x.rw', '/pricing', 'fr');
    expect(a.canonical).toBe('https://x.rw/fr/pricing');
    expect(a.languages).toEqual({
      rw: 'https://x.rw/rw/pricing',
      en: 'https://x.rw/en/pricing',
      fr: 'https://x.rw/fr/pricing',
      'x-default': 'https://x.rw/pricing',
    });
  });
});

describe('robots (S28-01)', () => {
  it('never blocks a shop address that starts like a private folder', () => {
    const blocks = (path: string) =>
      DISALLOWED.some((rule) =>
        rule.endsWith('$') ? path === rule.slice(0, -1) : path.startsWith(rule),
      );
    expect(blocks('/me/devices')).toBe(true);
    expect(blocks('/shop')).toBe(true);
    for (const slug of ['/meshack-repairs', '/shoprite-phones', '/adminex', '/p-fix']) {
      expect(blocks(slug)).toBe(false);
    }
  });
});
