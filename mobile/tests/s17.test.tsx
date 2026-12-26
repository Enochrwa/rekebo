import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { AdminMoney } from '../src/features/billing/AdminMoney';
import { CustomerDeposits, ShopTicketDeposits } from '../src/features/deposits/Deposits';
import { safePath } from '../src/lib/push/paths';
import { noticePath } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

async function mount(ui: ReactElement, routes: (path: string) => unknown) {
  const POST = jest.fn((_path: string, _init?: unknown) => res(deposit({ state: 'paying' })));
  const client = { GET: jest.fn((path: string) => res(routes(path))), POST, PUT: jest.fn() };
  const state = () => ({ status: 'authenticated', user: { roles: [] } });
  const auth = { client, getAccessToken: async () => 'x', subscribe: () => () => undefined, getState: state, restore: async () => undefined } as unknown as AuthManager;
  await render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity, refetchInterval: false } } })}>
      <I18nProvider>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { POST };
}

const deposit = (over: Record<string, unknown> = {}) => ({ id: 'd1', ticket_id: 't1', reference: 'DEP-1', milestone: 'parts', amount: 5000, currency: 'RWF', note: null, state: 'requested', held: 0, released_amount: 0, refunded_amount: 0, release_due_at: null, failure_code: null, phone_last4: null, created_at: '2027-08-02T00:00:00Z', can_pay: true, can_release: false, can_cancel: false, can_refund: false, ...over });
const view = (items: unknown[], over: Record<string, unknown> = {}) => ({ enabled: true, items, max_parts: 0, max_completion: 0, ...over });

it('sends the customer a prompt with an idempotency key', async () => {
  const { POST } = await mount(<CustomerDeposits ticketId="t1" />, () => view([deposit()]));
  await fireEvent.changeText(await screen.findByLabelText(/Number that pays/), '0788123456');
  await fireEvent.press(screen.getByTestId('pay-deposit'));
  await waitFor(() => expect(POST).toHaveBeenCalled());
  const [path, init] = POST.mock.calls[0] as [string, { body: unknown; params: { header: Record<string, string> } }];
  expect(path).toBe('/v1/me/deposits/{deposit_id}/pay');
  expect(init.body).toEqual({ phone: '0788123456' });
  expect(init.params.header['Idempotency-Key']).toBeTruthy();
});

it('lets the shop ask within the limit', async () => {
  const { POST } = await mount(<ShopTicketDeposits businessId="b1" ticketId="t1" />, () => view([], { max_completion: 10000 }));
  await fireEvent.changeText(await screen.findByLabelText('Amount (RWF)'), '4000');
  await fireEvent.press(screen.getByTestId('ask-deposit'));
  await waitFor(() => expect(POST).toHaveBeenCalled());
  expect((POST.mock.calls[0]![1] as { body: unknown }).body).toEqual({ milestone: 'completion', amount: 4000, note: null });
});

it('shares out a decided case once, however many deposits it holds', async () => {
  const row = (ref: string, amount: number) => ({ kind: 'awaiting_settlement', business_name: 'Fix', amount, currency: 'RWF', deposit_reference: ref, dispute_id: 'x1', transfer_id: null, transfer_kind: null, failure_code: null });
  const { POST } = await mount(<AdminMoney />, (p) => (p.endsWith('books') ? [] : [row('DEP-1', 1000), row('DEP-2', 2000)]));
  await fireEvent.changeText(await screen.findByLabelText('Return to customer (RWF)'), '3000');
  await fireEvent.press(screen.getByTestId('settle-DEP-1'));
  await waitFor(() => expect(POST).toHaveBeenCalled());
  expect(screen.queryByTestId('settle-DEP-2')).toBeNull();
});

it('opens only known routes from deposit notices', () => {
  const shop = noticePath('hold.shop_funded', { business_id: 'b1', ticket_id: 't1' });
  expect(shop).toBe('/biz/b1/repair?ticketId=t1');
  expect(safePath(shop)).toBe(shop);
  expect(noticePath('hold.funded', { request_id: 'r1' })).toBe('/requests/r1');
});
