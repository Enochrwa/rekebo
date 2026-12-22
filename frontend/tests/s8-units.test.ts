import { messages } from '@rekebo/i18n';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { CUSTOMER_REASONS, SHOP_REASONS, dayLabel } from '@/features/disputes/lib';
import { noticeHref } from '@/features/notifications/notices';
import { PassportCard } from '@/features/technician/passport-card';

const data = {
  public_code: 'ABCD2345EFGH', display_name: 'Jean Claude', headline: 'Phone screens', bio: null, languages: ['rw', 'fr'], started_year: 2016, skills: ['Smartphones'],
  jobs: { total: 12, confirmed: 9, since_month: '2025-03', shops: 2, on_time_percent: 91, by_category: [{ category: 'Smartphones', count: 12 }], truth_label: 'measured' },
  rating: { average: 4.6, count: 8 },
  credentials: [{ id: '1', kind: 'certificate', title: 'Mobile repair L2', issuer: 'IPRC', year: 2021, status: 'verified', truth_label: 'inspected', review_note: null }, { id: '2', kind: 'training', title: 'Soldering', issuer: null, year: null, status: 'reported', truth_label: 'reported', review_note: null }],
  endorsements: [{ shop: { name: 'Kigali Fix', slug: 'kigali-fix' }, since: '2026-01-01T00:00:00Z' }], shops: [{ name: 'Kigali Fix', slug: 'kigali-fix' }],
} as never;

describe('Technician Passport page', () => {
  it('renders without hooks, with truth labels and no customer data', () => {
    const html = renderToStaticMarkup(createElement(PassportCard, { data, locale: 'en' }));
    expect(html).toContain('Jean Claude');
    expect(html).toContain('data-truth="inspected"');
    expect(html).toContain('data-truth="reported"');
    expect(html).toContain('/kigali-fix');
    expect(html).toContain('never shows customers');
    expect(html).not.toMatch(/\+250|RWF|phone number:/);
  });
  it('is available in French', () => {
    expect(renderToStaticMarkup(createElement(PassportCard, { data, locale: 'fr' }))).toContain('jamais de clients');
  });
});

describe('disputes', () => {
  it('offers each side only its own reasons, all translated', () => {
    expect(CUSTOMER_REASONS).not.toContain('abuse' as never);
    expect(SHOP_REASONS).not.toContain('wrong_part' as never);
    for (const lang of ['en', 'fr'] as const) {
      const reasons = (messages[lang] as unknown as { disputes: { reasons: Record<string, string> } }).disputes.reasons;
      for (const r of [...CUSTOMER_REASONS, ...SHOP_REASONS]) expect(reasons[r], `${lang}:${r}`).toBeTruthy();
    }
  });
  it('formats days and tolerates a missing date', () => {
    expect(dayLabel(null)).toBe('');
    expect(dayLabel('2026-12-19T10:00:00Z')).toMatch(/19/);
  });
  it('links each new alert to the right screen', () => {
    expect(noticeHref({ kind: 'dispute.opened_for_shop', params: { business_id: 'b1', dispute_id: 'd1' } })).toBe('/shop/b1/disputes/d1');
    expect(noticeHref({ kind: 'dispute.update_for_customer', params: { dispute_id: 'd1' } })).toBe('/me/disputes/d1');
    expect(noticeHref({ kind: 'shop.weekly_summary', params: { business_id: 'b1' } })).toBe('/shop/b1/summary');
    expect(noticeHref({ kind: 'privacy.export_ready', params: {} })).toBe('/account/privacy');
  });
});
