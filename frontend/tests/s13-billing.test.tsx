import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { ShopBilling } from '@/features/billing/shop-billing';
import { noticeHref } from '@/features/notifications/notices';
import { fakeManager, ok, renderWith } from './helpers';

const plus = { code: 'plus', price: 5000, currency: 'RWF', on_sale: true, capabilities: { 'quotes.monthly_limit': 200, 'shop.subdomain': true } };
const view = (over: Record<string, unknown> = {}) => ({
  plan_code: 'pilot',
  pilot_ends_at: null,
  subscription: null,
  proof: { enquiries: 1, needed: 3, unlocked: false, monthly_target: 3 },
  pay_to: { momo_pay_code: '*182#', account_name: 'Rekebo' },
  open_invoice: null,
  invoices: [],
  guarantee_months: [],
  ...over,
});

const manager = (billing: unknown, role = 'owner') => {
  const m = fakeManager({}, { status: 'authenticated' });
  m.client.GET.mockImplementation(async (path: string) =>
    ok(path === '/v1/plans' ? [plus] : path.endsWith('/subscription') ? billing : { my_role: role }),
  );
  return m;
};

describe('Plan and billing (S13)', () => {
  it('offers nothing to pay before the guarantee is met', async () => {
    renderWith(<ShopBilling businessId="b1" />, manager(view()));
    expect(await screen.findByText(/1 of 3 genuine enquiries/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Get an invoice' })).toBeNull();
  });

  it('sends the transaction ID with an idempotency key', async () => {
    const invoice = { id: 'i1', reference: 'RKB-ABC', plan_code: 'plus', months: 1, amount: 5000, currency: 'RWF', status: 'open', due_at: '2027-01-01T00:00:00Z', created_at: '2026-12-23T00:00:00Z', momo_txn_id: null, reject_reason: null };
    const billing = view({ open_invoice: invoice, invoices: [invoice] });
    const m = manager(billing);
    m.client.POST.mockImplementation(vi.fn(async () => ok(billing)));
    renderWith(<ShopBilling businessId="b1" />, m);
    await userEvent.type(await screen.findByLabelText('Mobile money transaction ID'), 'MP12345678');
    await userEvent.click(screen.getByRole('button', { name: 'I have paid' }));
    const [path, init] = m.client.POST.mock.calls[0]!;
    expect(path).toBe('/v1/businesses/{business_id}/invoices/{invoice_id}/payment');
    expect(init.body).toEqual({ momo_txn_id: 'MP12345678' });
    expect(init.params.header['Idempotency-Key']).toBeTruthy();
  });

  it('opens billing from a notice', () => {
    expect(noticeHref({ kind: 'billing.past_due', params: { business_id: 'b1' } })).toBe('/shop/b1/billing');
  });
});
