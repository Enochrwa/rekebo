import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { AdminPaymentsScreen, canManageBilling } from '../src/features/billing/AdminPayments';
import { BillingScreen } from '../src/features/billing/Billing';
import { noticePath } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';
import { safePath } from '../src/lib/push/paths';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

async function mount(ui: ReactElement, routes: Record<string, unknown>) {
  const POST = jest.fn((_path: string, _init?: unknown) => res({}));
  const client = { GET: jest.fn((path: string) => res(routes[path] ?? [])), POST, PUT: jest.fn() };
  const state = () => ({ status: 'authenticated', user: { roles: [] } });
  const auth = { client, getAccessToken: async () => 'x', subscribe: () => () => undefined, getState: state, restore: async () => undefined } as unknown as AuthManager;
  await render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <I18nProvider>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { POST };
}

const invoice = { id: 'i1', reference: 'RKB-ABC', plan_code: 'plus', months: 1, amount: 5000, currency: 'RWF', status: 'open', due_at: '2027-01-01T00:00:00Z', created_at: '2026-12-23T00:00:00Z', momo_txn_id: null, reject_reason: null };
const view = { plan_code: 'pilot', pilot_ends_at: null, subscription: null, proof: { enquiries: 3, needed: 3, unlocked: true, monthly_target: 3 }, pay_to: { momo_pay_code: '*182#', account_name: 'Rekebo' }, open_invoice: invoice, invoices: [invoice], guarantee_months: [] };

it('shows the invoice but takes no payment in the app by default', async () => {
  await mount(<BillingScreen businessId="b1" />, { '/v1/businesses/{business_id}/subscription': view, '/v1/businesses/{business_id}': { my_role: 'owner' } });
  await screen.findByTestId('open-invoice');
  expect(screen.getByText(/Payments are not taken in the app/)).toBeTruthy();
  expect(screen.queryByTestId('send-txn')).toBeNull();
});

it('lets an admin confirm with the amount from the statement', async () => {
  const { POST } = await mount(<AdminPaymentsScreen />, { '/v1/admin/billing/invoices': [{ ...invoice, status: 'submitted', momo_txn_id: 'MP123456', business_id: 'b1', business_name: 'Shop' }] });
  await fireEvent.changeText(await screen.findByLabelText('Amount received'), '5000');
  await fireEvent.press(screen.getByTestId('confirm-i1'));
  expect(POST.mock.calls[0]?.[1]).toMatchObject({ body: { amount_received: 5000 } });
});

it('routes billing alerts and guards the admin entry', () => {
  expect(noticePath('billing.ended', { business_id: 'b1' })).toBe('/biz/b1/billing');
  expect(safePath('/biz/b1/billing')).toBe('/biz/b1/billing');
  expect(canManageBilling(['moderator'])).toBe(false);
});
