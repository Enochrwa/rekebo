import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Share } from 'react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { AdminPaymentsScreen } from '../src/features/billing/AdminPayments';
import { BillingScreen } from '../src/features/billing/Billing';
import { noticePath } from '../src/features/requests/model';
import { friendlyError } from '../src/lib/call';
import { I18nProvider } from '../src/lib/i18n';
import { ApiError } from '@rekebo/api-client';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
const mockFlags = { billingPay: true };
jest.mock('../src/lib/client-config', () => ({ useFlags: () => mockFlags }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

type Init = { params?: { query?: { status?: string } } };

async function mount(ui: ReactElement, routes: (path: string, init?: Init) => unknown, posted: unknown = {}) {
  const POST = jest.fn((_path: string, _init?: unknown) => res(posted));
  const client = { GET: jest.fn((path: string, init?: Init) => res(routes(path, init) ?? [])), POST, PUT: jest.fn() };
  const state = () => ({ status: 'authenticated', user: { roles: [] } });
  const auth = { client, getAccessToken: async () => 'x', subscribe: () => () => undefined, getState: state, restore: async () => undefined } as unknown as AuthManager;
  await render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } })}>
      <I18nProvider>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { POST };
}

const invoice = { id: 'i1', reference: 'RKB-ABC', plan_code: 'plus', months: 1, amount: 5000, currency: 'RWF', status: 'open', due_at: '2027-01-01T00:00:00Z', created_at: '2026-12-23T00:00:00Z', momo_txn_id: null, reject_reason: null, paid_at: null, paid_via: null };
const attempt = (over: Record<string, unknown> = {}) => ({ id: 'p1', invoice_id: 'i1', invoice_reference: 'RKB-ABC', reference: 'PAY-1', amount: 5000, currency: 'RWF', status: 'pending', failure_code: null, review_reason: null, resolution: null, phone_last4: '3456', ...over });
const view = (over: Record<string, unknown> = {}) => ({ plan_code: 'pilot', pilot_ends_at: null, subscription: null, proof: { enquiries: 3, needed: 3, unlocked: true, monthly_target: 3 }, pay_to: { momo_pay_code: '*182#', account_name: 'Rekebo' }, open_invoice: invoice, invoices: [invoice], guarantee_months: [], online_payment: true, payments: [], ...over });
const shop = (billing: unknown) => (path: string) => (path.endsWith('/subscription') ? billing : path === '/v1/businesses/{business_id}' ? { my_role: 'owner', name: 'Kigali Fix' } : []);

afterEach(() => {
  mockFlags.billingPay = true;
});

it('sends a prompt to the typed number with an idempotency key', async () => {
  const { POST } = await mount(<BillingScreen businessId="b1" />, shop(view()), attempt());
  await fireEvent.changeText(await screen.findByLabelText(/Number that pays/), '0788123456');
  await fireEvent.press(screen.getByTestId('send-prompt'));
  await waitFor(() => expect(POST).toHaveBeenCalled());
  expect(POST.mock.calls[0]?.[0]).toBe('/v1/businesses/{business_id}/invoices/{invoice_id}/payments');
  expect(POST.mock.calls[0]?.[1]).toMatchObject({ body: { phone: '0788123456' }, params: { header: { 'Idempotency-Key': expect.any(String) } } });
});

it('waits for the payer and hides the other ways to pay', async () => {
  const { POST } = await mount(<BillingScreen businessId="b1" />, shop(view({ payments: [attempt()] })), attempt());
  await screen.findByTestId('payment-waiting');
  expect(screen.queryByTestId('send-txn')).toBeNull();
  await waitFor(() => expect(POST.mock.calls[0]?.[0]).toBe('/v1/businesses/{business_id}/payments/{payment_id}/check'));
});

it('takes no payment where the store does not allow it', async () => {
  mockFlags.billingPay = false;
  await mount(<BillingScreen businessId="b1" />, shop(view()));
  await screen.findByTestId('open-invoice');
  expect(screen.queryByTestId('send-prompt')).toBeNull();
});

it('shares a receipt for a paid invoice', async () => {
  const share = jest.spyOn(Share, 'share').mockResolvedValue({ action: 'sharedAction', activityType: undefined });
  const paid = { ...invoice, status: 'paid', paid_at: '2026-12-24T10:00:00Z', paid_via: 'online' };
  await mount(<BillingScreen businessId="b1" />, shop(view({ open_invoice: null, invoices: [paid] })));
  await fireEvent.press(await screen.findByTestId('receipt-i1'));
  expect((share.mock.calls[0]?.[0] as { message: string }).message).toContain('RKB-ABC');
});

it('lets staff record a refund', async () => {
  const row = { ...attempt({ status: 'review', review_reason: 'amount_mismatch' }), business_name: 'Shop', received: 1000, provider_ref: null };
  const { POST } = await mount(<AdminPaymentsScreen />, (path, init) => (path === '/v1/admin/billing/payments' && init?.params?.query?.status === 'review' ? [row] : []));
  await fireEvent.changeText(await screen.findByLabelText('Refund transaction ID'), 'MP-REF-1');
  await fireEvent.press(screen.getByTestId('refunded-p1'));
  await waitFor(() => expect(POST).toHaveBeenCalled());
  expect(POST.mock.calls[0]?.[1]).toMatchObject({ body: { action: 'refunded', refund_ref: 'MP-REF-1' } });
});

it('routes the new alerts and explains payment problems', () => {
  expect(noticePath('billing.payment_failed', { business_id: 'b1' })).toBe('/biz/b1/billing');
  expect(noticePath('billing.payment_review', { business_id: 'b1' })).toBe('/biz/b1/billing');
  const error = new ApiError(409, 'payment.in_progress');
  expect(friendlyError(error).key).toBe('problems.payment.in_progress');
});
