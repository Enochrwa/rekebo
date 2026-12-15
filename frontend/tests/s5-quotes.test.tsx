import { messages } from '@rekebo/i18n';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { QuoteBuilder } from '@/features/quotes/builder';
import { QuoteCompare } from '@/features/quotes/compare';
import { draftProblem, duration, emptyQuote, lineTotal, money, newLine, quoteNoticeHref, quoteTotal, toBody } from '@/features/quotes/lib';
import { noticeHref } from '@/features/notifications/notices';
import { fakeManager, ok, renderWith } from './helpers';

const pub = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn() }));
vi.mock('@/lib/public-client', () => ({ publicClient: () => pub, apiLang: () => 'en' }));
vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn() }) }));

const shop = { business_id: 'b1', name: 'Mugisha Repair', slug: 'mugisha', verification_tier: 'basic', distance_m: 900, contact_phone: null, whatsapp_phone: null, approved_quotes_12m: 4 };
const quote = (over: Record<string, unknown> = {}) => ({
  id: 'q1', request_id: 'r1', status: 'sent', shop, currency: 'RWF', total_amount: 35000, warranty_days: 30, turnaround_hours: 24,
  valid_until: '2027-01-01T00:00:00Z', note: null, sent_at: '2026-12-14T00:00:00Z', etag: '"habc"', badges: ['lowest_price'], snapshot: null,
  part_quality: { grade: 'oem', rank: 5 },
  lines: [{ id: 'l1', position: 1, kind: 'labour', description: 'Fit screen', part_grade: null, quantity: 1, unit_amount: 5000, amount: 5000, catalog_item_id: null }],
  ...over,
});
const compare = (quotes: unknown[], over: Record<string, unknown> = {}) => ({ request_id: 'r1', request_status: 'matched', approved_quote_id: null, quotes, ...over });

describe('quote draft maths and validation', () => {
  it('totals lines and ignores half-typed numbers', () => {
    const d = emptyQuote();
    d.lines = [{ ...newLine('labour'), description: 'Labour', quantity: '2', unit: '5000' }, { ...newLine('part'), description: 'Screen', grade: 'oem', unit: '30000' }, { ...newLine('other'), quantity: '', unit: '1' }];
    expect(lineTotal(d.lines[0]!)).toBe(10000);
    expect(quoteTotal(d)).toBe(40000);
  });
  it('blocks sending without a price or without the quality of every part', () => {
    const d = emptyQuote();
    expect(draftProblem(d)).toBe('needLine');
    d.lines = [{ ...newLine('part'), description: 'Screen', unit: '30000' }];
    expect(draftProblem(d)).toBe('needGrade');
    d.lines[0]!.grade = 'oem';
    expect(draftProblem(d)).toBeNull();
  });
  it('builds the API body with whole numbers and no grade on labour', () => {
    const d = emptyQuote();
    d.lines = [{ ...newLine('labour'), description: ' Labour ', unit: '5000', grade: 'oem' }];
    expect(toBody(d)).toMatchObject({ warranty_days: 30, turnaround_hours: 24, valid_days: 3, note: null });
    expect(toBody(d).lines[0]).toMatchObject({ description: 'Labour', part_grade: null, quantity: 1, unit_amount: 5000 });
  });
  it('formats money and durations', () => {
    expect(money(35000)).toBe('35,000 RWF');
    expect(duration(5)).toEqual({ unit: 'hours', n: 5 });
    expect(duration(72)).toEqual({ unit: 'days', n: 3 });
  });
  it('sends quote alerts to the right screen', () => {
    expect(quoteNoticeHref('quote.approved', { business_id: 'b', quote_id: 'q' })).toBe('/shop/b/quotes/q');
    expect(noticeHref({ kind: 'quote.received', params: { request_id: 'r' } })).toBe('/me/requests/r');
    expect(noticeHref({ kind: 'request.new', params: { business_id: 'b', request_id: 'r' } })).toBe('/shop/b/requests/r');
  });
});

describe('copy', () => {
  it('has every quote string in all three languages, in the same shape', () => {
    const keys = (o: unknown, p = ''): string[] => Object.entries(o as Record<string, unknown>).flatMap(([k, v]) => (typeof v === 'object' && v ? keys(v, `${p}${k}.`) : [`${p}${k}`]));
    const en = keys(messages.en.quotes).sort();
    for (const l of ['rw', 'fr'] as const) expect(keys(messages[l].quotes).sort()).toEqual(en);
    for (const g of ['genuine', 'oem', 'aftermarket_a', 'aftermarket_b', 'refurbished', 'used']) expect(messages.en.quotes.grades).toHaveProperty(g);
  });
});

describe('QuoteCompare (guest with a tracking link)', () => {
  beforeEach(() => { pub.GET.mockReset(); pub.POST.mockReset(); });

  it('shows the factors and badges side by side', async () => {
    pub.GET.mockResolvedValue(ok(compare([quote(), quote({ id: 'q2', total_amount: 50000, badges: ['best_parts'], shop: { ...shop, name: 'Kamali' } })])));
    renderWith(<QuoteCompare requestId="r1" who={{ kind: 'track', token: 'tok' }} enabled />, fakeManager());
    expect(await screen.findByText('Mugisha Repair')).toBeInTheDocument();
    expect(screen.getByText('35,000 RWF')).toBeInTheDocument();
    expect(screen.getByText('Lowest price')).toBeInTheDocument();
    expect(screen.getByText('Best parts')).toBeInTheDocument();
    expect(screen.getAllByText('OEM / equivalent quality')).toHaveLength(2);
  });

  it('verifies the phone, then approves with the exact version the customer saw', async () => {
    pub.GET.mockResolvedValue(ok(compare([quote()])));
    pub.POST.mockImplementation(async (path: string) => {
      if (path === '/v1/guest/otp') return ok({}, 202);
      if (path === '/v1/guest/verify') return ok({ guest_token: 'g-token' });
      return ok(compare([quote({ status: 'approved', snapshot: { approved_at: 'x', sha256: 'ab'.repeat(32) } })], { approved_quote_id: 'q1', request_status: 'approved' }));
    });
    renderWith(<QuoteCompare requestId="r1" who={{ kind: 'track', token: 'tok' }} enabled />, fakeManager());
    fireEvent.click(await screen.findByRole('button', { name: 'Approve this quote' }));
    fireEvent.change(await screen.findByLabelText('Your phone number'), { target: { value: '0788123456' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send code' }));
    fireEvent.change(await screen.findByLabelText('Code'), { target: { value: '123456' } });
    fireEvent.click(screen.getByRole('button', { name: 'Confirm and approve' }));
    await waitFor(() => expect(screen.getByText('You approved this quote')).toBeInTheDocument());
    const call = pub.POST.mock.calls.find((c) => c[0] === '/v1/quotes/{quote_id}/approve')!;
    expect(call[1].params.header).toMatchObject({ 'If-Match': '"habc"', 'X-Guest-Token': 'g-token' });
    expect(call[1].params.header['Idempotency-Key']).toMatch(/[0-9a-f-]{36}/);
  });

  it('says plainly when the quote expired', async () => {
    pub.GET.mockResolvedValue(ok(compare([quote({ status: 'expired' })])));
    renderWith(<QuoteCompare requestId="r1" who={{ kind: 'track', token: 'tok' }} enabled />, fakeManager());
    expect(await screen.findByText('Expired')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Approve this quote' })).toBeNull();
  });
});

describe('QuoteBuilder', () => {
  it('saves a draft with an idempotency key, then sends it with the ETag it got back', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    const q = { id: 'q9', request_id: 'r1', status: 'draft', revision: 1, total_amount: 5000, currency: 'RWF', lines: [], valid_days: 3, note: null, supersedes_id: null, decided_at: null, etag: '"r1"', warranty_days: 30, turnaround_hours: 24, valid_until: null, walk_in: false, item: 'Phones', district_name: 'Gasabo', created_at: 'x', sent_at: null, public_code: 'P' };
    m.client.GET.mockImplementation(async (path: string) => {
      if (path.endsWith('/requests/{request_id}')) return ok({ category_name: 'Phones', district_name: 'Gasabo', description: 'cracked screen', fault_code: null });
      if (path.endsWith('/quote-suggestions')) return ok([]);
      return ok({ items: [], next_cursor: null });
    });
    m.client.POST.mockImplementation(async (path: string) => {
      if (path.endsWith('/send')) return ok({ ...q, status: 'sent' });
      return { data: q, response: new Response(null, { status: 201, headers: { ETag: '"r1"' } }) };
    });
    renderWith(<QuoteBuilder businessId="b1" requestId="r1" />, m);
    fireEvent.change(await screen.findByLabelText('What'), { target: { value: 'Fit new screen' } });
    fireEvent.change(screen.getByLabelText('Price each (RWF)'), { target: { value: '5000' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send quote' }));
    fireEvent.click((await screen.findAllByRole('button', { name: 'Send quote' }))[0]!);
    await waitFor(() => expect(m.client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/quotes/{quote_id}/send', expect.anything()));
    const create = m.client.POST.mock.calls.find((c) => c[0] === '/v1/businesses/{business_id}/quotes')!;
    expect(create[1].params.header['Idempotency-Key']).toBeTruthy();
    const send = m.client.POST.mock.calls.find((c) => String(c[0]).endsWith('/send'))!;
    expect(send[1].params.header['If-Match']).toBe('"r1"');
  });
});
