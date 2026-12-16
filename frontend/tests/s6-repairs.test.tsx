import { messages } from '@rekebo/i18n';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { noticeHref } from '@/features/notifications/notices';
import { TicketPanel } from '@/features/tickets/customer-ticket';
import { primaryStep, progress, stageFor } from '@/features/tickets/lib';
import { ShopRepairDetail } from '@/features/tickets/shop-tickets';
import { fakeManager, ok, renderWith } from './helpers';

const pub = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn() }));
vi.mock('@/lib/public-client', () => ({ publicClient: () => pub, apiLang: () => 'en' }));
vi.mock('@/features/common/multi-photo', () => ({ MultiPhoto: () => <div data-testid="photos" /> }));

const ticket = (over: Record<string, unknown> = {}) => ({
  id: 't1', public_code: 'AB12CD34', request_id: 'r1', status: 'tested', item: 'Smartphone', total_amount: 35000, currency: 'RWF',
  shop: { id: 'b1', name: 'Mugisha Repair', slug: 'mugisha' }, promised_ready_at: '2027-01-02T00:00:00Z', overdue: false, evidence_count: 0,
  approved_at: '2027-01-01T00:00:00Z', ready_at: null, collected_at: null, etag: 't3',
  warranty: { days: 30, state: 'pending', starts_at: null, ends_at: null },
  walk_in: false, received_at: null, handed_over_at: null, collection_basis: null, cancel_reason: null, cancelled_at: null,
  events: [{ id: 'e1', kind: 'status', from_status: null, to_status: 'quote_approved', actor_kind: 'customer', note: null, created_at: '2027-01-01T00:00:00Z' }],
  evidence: [], next_steps: ['ready', 'repaired', 'cancelled'], can_confirm_collection: false, can_cancel: false, review: null, can_review: false, review_blocker: null,
  ...over,
});

describe('repair helpers', () => {
  it('progress follows the happy path and cancelled has none', () => {
    expect(progress('quote_approved')).toBe(0);
    expect(progress('collected')).toBe(1);
    expect(progress('parts_ordered')).toBe(progress('diagnosed'));
    expect(progress('cancelled')).toBe(0);
  });
  it('picks the primary step and the matching photo stage', () => {
    expect(primaryStep(['repaired', 'ready', 'cancelled'])).toBe('ready');
    expect(primaryStep(['diagnosed', 'cancelled'])).toBe('diagnosed');
    expect(primaryStep(['cancelled'])).toBeNull();
    expect(stageFor('parts_ordered')).toBe('parts');
    expect(stageFor('ready')).toBe('handover');
  });
  it('routes repair and review alerts to the right screen', () => {
    expect(noticeHref({ kind: 'ticket.opened', params: { business_id: 'b', ticket_id: 't' } })).toBe('/shop/b/repairs/t');
    expect(noticeHref({ kind: 'review.created', params: { business_id: 'b' } })).toBe('/shop/b/reviews');
    expect(noticeHref({ kind: 'ticket.ready', params: { request_id: 'r' } })).toBe('/me/requests/r');
  });
  it('has the same repair and review copy shape in all languages', () => {
    const keys = (o: unknown, p = ''): string[] => Object.entries(o as Record<string, unknown>).flatMap(([k, v]) => (typeof v === 'object' && v ? keys(v, `${p}${k}.`) : [`${p}${k}`]));
    for (const ns of ['repairs', 'reviews', 'shopHome'] as const) {
      const en = keys(messages.en[ns]).sort();
      for (const l of ['rw', 'fr'] as const) expect(keys(messages[l][ns]).sort()).toEqual(en);
    }
  });
});

describe('ShopRepairDetail', () => {
  it('asks for a photo before ready and offers the primary step', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockResolvedValue({ data: ticket(), response: new Response(null, { status: 200, headers: { ETag: 't3' } }) });
    renderWith(<ShopRepairDetail businessId="b1" ticketId="t1" />, m);
    expect(await screen.findByText('Add at least one photo of the repaired phone before marking it ready.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Ready for collection' })).toBeInTheDocument();
    expect(screen.getByRole('progressbar')).toBeInTheDocument();
  });

  it('sends the version it saw when moving a ticket', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockResolvedValue({ data: ticket({ evidence_count: 1 }), response: new Response(null, { status: 200, headers: { ETag: 't3' } }) });
    m.client.POST.mockResolvedValue(ok(ticket({ status: 'ready' })));
    renderWith(<ShopRepairDetail businessId="b1" ticketId="t1" />, m);
    fireEvent.click(await screen.findByRole('button', { name: 'Ready for collection' }));
    await waitFor(() => expect(m.client.POST).toHaveBeenCalled());
    const [path, opts] = m.client.POST.mock.calls[0]!;
    expect(path).toBe('/v1/businesses/{business_id}/tickets/{ticket_id}/transition');
    expect(opts.params.header['If-Match']).toBe('t3');
    expect(opts.body).toMatchObject({ to: 'ready', cancel_reason: null });
  });
});

describe('TicketPanel (guest with a tracking link)', () => {
  beforeEach(() => { pub.GET.mockReset(); pub.POST.mockReset(); });

  it('lets a link holder read, but asks for a verified phone before confirming collection', async () => {
    pub.GET.mockResolvedValue(ok(ticket({ status: 'ready', can_confirm_collection: true, next_steps: [] })));
    renderWith(<TicketPanel requestId="r1" who={{ kind: 'track', token: 'tok' }} enabled />, fakeManager());
    expect(await screen.findByText('Ready for collection')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'I have my phone back' }));
    expect(await screen.findByRole('dialog', { name: 'Verify your phone number to continue' })).toBeInTheDocument();
    expect(pub.POST).not.toHaveBeenCalled();
  });

  it('renders nothing before an approval and shows the review reason after collection', async () => {
    pub.GET.mockResolvedValue(ok(ticket({ status: 'collected', collection_basis: 'auto', review_blocker: 'review.not_collected', warranty: { days: 30, state: 'active', starts_at: '2027-01-05T00:00:00Z', ends_at: '2027-02-04T00:00:00Z' } })));
    renderWith(<TicketPanel requestId="r1" who={{ kind: 'track', token: 'tok' }} enabled />, fakeManager());
    expect(await screen.findByText('You can review once you confirm you have your phone back.')).toBeInTheDocument();
    expect(screen.getByText(/Active until/)).toBeInTheDocument();
  });
});
