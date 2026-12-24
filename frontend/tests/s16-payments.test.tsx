import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { AdminBilling } from '@/features/billing/admin-billing';
import { Receipt } from '@/features/billing/receipt';
import { ShopBilling } from '@/features/billing/shop-billing';
import { noticeHref } from '@/features/notifications/notices';
import { fakeManager, ok, renderWith } from './helpers';

const invoice = { id: 'i1', reference: 'RKB-ABC', plan_code: 'plus', months: 1, amount: 5000, currency: 'RWF', status: 'open', due_at: '2027-01-01T00:00:00Z', created_at: '2026-12-23T00:00:00Z', momo_txn_id: null, reject_reason: null, paid_at: null, paid_via: null };
const attempt = (over: Record<string, unknown> = {}) => ({ id: 'p1', invoice_id: 'i1', invoice_reference: 'RKB-ABC', reference: 'PAY-1', amount: 5000, currency: 'RWF', status: 'pending', failure_code: null, review_reason: null, resolution: null, phone_last4: '3456', expires_at: '2027-01-01T00:00:00Z', created_at: '2026-12-24T00:00:00Z', completed_at: null, ...over });
const view = (over: Record<string, unknown> = {}) => ({
  plan_code: 'pilot', pilot_ends_at: null, subscription: null,
  proof: { enquiries: 3, needed: 3, unlocked: true, monthly_target: 3 },
  pay_to: { momo_pay_code: '*182#', account_name: 'Rekebo' },
  open_invoice: invoice, invoices: [invoice], guarantee_months: [], online_payment: true, payments: [],
  ...over,
});

const manager = (billing: unknown) => {
  const m = fakeManager({}, { status: 'authenticated' });
  m.client.GET.mockImplementation(async (path: string) =>
    ok(path === '/v1/plans' ? [] : path.endsWith('/subscription') ? billing : { my_role: 'owner', name: 'Kigali Fix' }),
  );
  return m;
};

describe('Online payment (S16)', () => {
  it('sends a prompt to the typed number with an idempotency key, keeping pay-by-hand', async () => {
    const m = manager(view());
    m.client.POST.mockImplementation(vi.fn(async () => ok(attempt())));
    renderWith(<ShopBilling businessId="b1" />, m);
    await userEvent.type(await screen.findByLabelText(/Number that pays/), '0788123456');
    expect(screen.getByLabelText('Mobile money transaction ID')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: /Send the prompt for/ }));
    const [path, init] = m.client.POST.mock.calls[0]!;
    expect(path).toBe('/v1/businesses/{business_id}/invoices/{invoice_id}/payments');
    expect(init.body).toEqual({ phone: '0788123456' });
    expect(init.params.header['Idempotency-Key']).toBeTruthy();
  });

  it('waits for the payer, checks by itself and hides every other way to pay', async () => {
    const m = manager(view({ payments: [attempt()] }));
    m.client.POST.mockImplementation(vi.fn(async () => ok(attempt())));
    renderWith(<ShopBilling businessId="b1" />, m);
    expect(await screen.findByText(/phone ending 3456/)).toBeTruthy();
    expect(screen.queryByLabelText('Mobile money transaction ID')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Cancel invoice' })).toBeNull();
    await vi.waitFor(() => expect(m.client.POST.mock.calls[0]?.[0]).toBe('/v1/businesses/{business_id}/payments/{payment_id}/check'));
  });

  it('says why an attempt failed and offers another', async () => {
    renderWith(<ShopBilling businessId="b1" />, manager(view({ payments: [attempt({ status: 'failed', failure_code: 'insufficient_funds' })] })));
    expect(await screen.findByText(/Not enough money/)).toBeTruthy();
    expect(screen.getByRole('button', { name: /Send the prompt for/ })).toBeTruthy();
  });

  it('asks for no second payment while money is held for review', async () => {
    renderWith(<ShopBilling businessId="b1" />, manager(view({ payments: [attempt({ status: 'review', review_reason: 'amount_mismatch' })] })));
    expect(await screen.findByText(/Do not pay again/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Send the prompt for/ })).toBeNull();
    expect(screen.queryByLabelText('Mobile money transaction ID')).toBeNull();
  });

  it('shows no online form when no provider is configured', async () => {
    renderWith(<ShopBilling businessId="b1" />, manager(view({ online_payment: false })));
    expect(await screen.findByLabelText('Mobile money transaction ID')).toBeTruthy();
    expect(screen.queryByLabelText(/Number that pays/)).toBeNull();
  });

  it('gives a receipt for a paid invoice', async () => {
    const paid = { ...invoice, status: 'paid', paid_at: '2026-12-24T10:00:00Z', paid_via: 'online' };
    renderWith(<Receipt businessId="b1" invoiceId="i1" />, manager(view({ open_invoice: null, invoices: [paid] })));
    expect(await screen.findByText('Mobile money, approved on the phone')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Print' })).toBeTruthy();
  });

  it('lets staff record a refund of money that could not be applied', async () => {
    const row = { ...attempt({ status: 'review', review_reason: 'amount_mismatch' }), business_id: 'b1', business_name: 'Kigali Fix', provider: 'sandbox', provider_ref: 'x', received: 1000, fee: 0, resolution_ref: null };
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockImplementation(async (path: string, init?: { params?: { query?: { status?: string } } }) => {
      if (path === '/v1/admin/billing/payments') return ok(init?.params?.query?.status === 'review' ? [row] : []);
      if (path === '/v1/admin/billing/settings') return ok({ unlock_enquiries: 3, monthly_guarantee: 3, invoice_due_days: 7, grace_days: 7, momo_pay_code: '', momo_account_name: '' });
      return ok([]);
    });
    m.client.POST.mockImplementation(vi.fn(async () => ok(row)));
    renderWith(<AdminBilling />, m);
    await userEvent.type(await screen.findByLabelText('Refund transaction ID'), 'MP-REF-1');
    await userEvent.click(screen.getByRole('button', { name: 'I sent it back' }));
    const [path, init] = m.client.POST.mock.calls[0]!;
    expect(path).toBe('/v1/admin/billing/payments/{payment_id}/resolve');
    expect(init.body).toEqual({ action: 'refunded', refund_ref: 'MP-REF-1' });
  });

  it('opens billing from the new notices', () => {
    for (const kind of ['billing.payment_failed', 'billing.payment_review']) {
      expect(noticeHref({ kind, params: { business_id: 'b1' } })).toBe('/shop/b1/billing');
    }
  });
});
