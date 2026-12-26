import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { cut, rate, thisMonth } from '@/features/commission/lib';
import { CommissionTerms, TicketCommission } from '@/features/commission/shop';
import { ShopTicketDeposits } from '@/features/deposits/deposits';
import { noticeHref } from '@/features/notifications/notices';
import { fakeManager, ok, renderWith } from './helpers';

const terms = { enabled: true, rate_bps: 200, version: '2026-12', accepted: false, accepted_at: null, can_accept: true };

const manager = (data: unknown) => {
  const m = fakeManager({}, { status: 'authenticated' });
  m.client.GET.mockImplementation(async () => ok(data));
  m.client.POST.mockImplementation(async () => ok(data));
  return m;
};

describe('Commission (S18)', () => {
  it('rounds in the shop’s favour and uses the Kigali month', () => {
    expect([rate(200), rate(250)]).toEqual(['2%', '2.5%']);
    expect([cut(1999, 200), cut(0, 200), cut(5000, 0)]).toEqual([39, 0, 0]);
    expect(thisMonth(new Date('2026-12-31T22:30:00Z'))).toBe('2027-01');
  });

  it('accepts exactly the version and rate on screen', async () => {
    const m = manager(terms);
    renderWith(<CommissionTerms businessId="b1" />, m);
    await userEvent.click(await screen.findByRole('button', { name: 'I accept 2% commission' }));
    expect(m.client.POST.mock.calls[0]?.[1].body).toEqual({ version: '2026-12', rate_bps: 200 });
  });

  it('warns what will be kept and waits for the terms before asking', async () => {
    renderWith(<ShopTicketDeposits businessId="b1" ticketId="t1" />, manager({ enabled: true, items: [], max_parts: 7000, max_completion: 10000, commission_bps: 200, commission_terms_required: true }));
    await userEvent.type(await screen.findByLabelText('Amount (RWF)'), '5000');
    expect(screen.getByText(/2% \(.*100.*\) is kept/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Ask the customer' })).toHaveProperty('disabled', true);
  });

  it('needs a real explanation for a challenge', async () => {
    const m = manager({ attribution: 'platform', basis: 'rekebo_request', rate_bps: 200, charged: 40, terms_required: false, can_challenge: true, review: null });
    renderWith(<TicketCommission businessId="b1" ticketId="t1" />, m);
    await userEvent.click(await screen.findByRole('button', { name: 'This was my own customer' }));
    const send = screen.getByRole('button', { name: 'Send for checking' });
    expect(send).toHaveProperty('disabled', true);
    await userEvent.type(screen.getByLabelText(/Explain/), 'Comes to us every month');
    await userEvent.click(send);
    expect(m.client.POST.mock.calls[0]?.[0]).toBe('/v1/businesses/{business_id}/tickets/{ticket_id}/commission/challenge');
  });

  it('opens the repair from a decision notice', () => {
    expect(noticeHref({ kind: 'commission.upheld', params: { business_id: 'b1', ticket_id: 't1' } })).toBe('/shop/b1/repairs/t1');
  });
});
