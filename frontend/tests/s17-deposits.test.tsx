import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { CustomerDeposits, ShopTicketDeposits } from '@/features/deposits/deposits';
import { noticeHref } from '@/features/notifications/notices';
import { fakeManager, ok, renderWith } from './helpers';

const deposit = (over: Record<string, unknown> = {}) => ({ id: 'd1', ticket_id: 't1', reference: 'DEP-1', milestone: 'parts', amount: 5000, currency: 'RWF', note: null, state: 'requested', held: 0, released_amount: 0, refunded_amount: 0, release_due_at: null, failure_code: null, phone_last4: null, created_at: '2027-08-02T00:00:00Z', can_pay: true, can_release: false, can_cancel: false, can_refund: false, ...over });
const view = (items: unknown[], over: Record<string, unknown> = {}) => ({ enabled: true, items, max_parts: 0, max_completion: 0, ...over });

const manager = (data: unknown) => {
  const m = fakeManager({}, { status: 'authenticated' });
  m.client.GET.mockImplementation(async () => ok(data));
  m.client.POST.mockImplementation(vi.fn(async () => ok(deposit({ state: 'paying' }))));
  return m;
};

describe('Deposits (S17)', () => {
  it('sends the customer a prompt with an idempotency key', async () => {
    const m = manager(view([deposit()]));
    renderWith(<CustomerDeposits ticketId="t1" />, m);
    await userEvent.type(await screen.findByLabelText(/Number that pays/), '0788123456');
    await userEvent.click(screen.getByRole('button', { name: /Send the prompt for/ }));
    const [path, init] = m.client.POST.mock.calls[0]!;
    expect(path).toBe('/v1/me/deposits/{deposit_id}/pay');
    expect(init.body).toEqual({ phone: '0788123456' });
    expect(init.params.header['Idempotency-Key']).toBeTruthy();
  });

  it('releases early only after a second tap', async () => {
    const m = manager(view([deposit({ state: 'held', held: 5000, can_pay: false, can_release: true })]));
    renderWith(<CustomerDeposits ticketId="t1" />, m);
    await userEvent.click(await screen.findByRole('button', { name: 'Give it to the shop now' }));
    expect(m.client.POST).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Yes, release it' }));
    expect(m.client.POST.mock.calls[0]?.[0]).toBe('/v1/me/deposits/{deposit_id}/release');
  });

  it('keeps a shop inside the limit', async () => {
    renderWith(<ShopTicketDeposits businessId="b1" ticketId="t1" />, manager(view([], { max_parts: 7000, max_completion: 10000 })));
    await userEvent.type(await screen.findByLabelText('Amount (RWF)'), '8000');
    expect(screen.getByRole('button', { name: 'Ask the customer' })).toHaveProperty('disabled', true);
  });

  it('opens the right page from a notice', () => {
    expect(noticeHref({ kind: 'hold.funded', params: { request_id: 'r1' } })).toBe('/me/requests/r1');
    expect(noticeHref({ kind: 'hold.shop_funded', params: { business_id: 'b1', ticket_id: 't1' } })).toBe('/shop/b1/repairs/t1');
  });
});
