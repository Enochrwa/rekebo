import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { noticePath } from '../src/features/requests/model';
import { TradeInScreen } from '../src/features/tradein/Owner';
import { ShopCard, type ShopTradeIn } from '../src/features/tradein/Shop';
import { ValueSummary, type DeviceValue } from '../src/features/tradein/Value';
import { I18nProvider } from '../src/lib/i18n';
import { safePath } from '../src/lib/push/paths';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

async function mount(ui: ReactElement, routes: Record<string, unknown> = {}) {
  const POST = jest.fn((_path: string, _init?: unknown) => res({ code: 'ABCDEFGH2345' }));
  const client = { GET: jest.fn((path: string) => res(routes[path] ?? [])), POST, PUT: jest.fn(), DELETE: jest.fn() };
  const state = () => ({ status: 'authenticated', user: { roles: [] } });
  const auth = { client, getAccessToken: async () => 'x', subscribe: () => () => undefined, getState: state, restore: async () => undefined } as unknown as AuthManager;
  await render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}>
      <I18nProvider>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { POST };
}

const value: DeviceValue = {
  state: 'ok', truth_label: 'estimated', method: 'value-v1', as_of: '2027-03-01', grade: 'b', currency: 'RWF',
  resale: { low: 90000, mid: 100000, high: 110000, confidence: 'medium', observations: 6, shops: 2, sales: 2, same_grade: true },
  trade_in: null, history: [], minimum_observations: 3,
};
const checks = { powers_on: true, screen: 'flawless', body: 'light_marks', battery: 'good', functions: 'all_work' } as const;
const device = { category_name: 'Phones', model_name: null, device_model_id: null, grade: 'b', truth_label: 'reported', checks } as const;

it('shows how sure a value is and on what evidence', async () => {
  await mount(<ValueSummary value={value} />);
  expect(screen.getByText('Medium confidence')).toBeTruthy();
  expect(screen.getByText('6 prices from 2 shops, 2 of them paid')).toBeTruthy();
});

it('gives the owner a hand-over code only after accepting', async () => {
  const trade = {
    id: 't1', status: 'accepted', device_id: 'd1', device, district_id: 'g', district_name: 'Gasabo', note: '', target: null,
    offers: [{ id: 'o1', shop: null, amount: 50000, currency: 'RWF', note: '', status: 'accepted', revised_amount: null, revision_note: '', you_pay: null }],
    created_at: '2027-03-01T08:00:00Z', expires_at: '2027-03-08T08:00:00Z', completed_at: null,
  };
  const { POST } = await mount(<TradeInScreen id="t1" />, { '/v1/me/trade-ins/{trade_in_id}': trade });
  await fireEvent.press(await screen.findByTestId('get-code'));
  expect(await screen.findByText(/ABCDEFGH2345/)).toBeTruthy();
  expect(POST).toHaveBeenCalledWith('/v1/me/trade-ins/{trade_in_id}/handover', expect.anything());
});

it('offers resale once the shop holds the device', async () => {
  const trade: ShopTradeIn = {
    id: 't1', status: 'completed', device, district_name: null, note: '', target: null, offer_count: 1,
    my_offer: { amount: 50000, currency: 'RWF', note: '', status: 'accepted', revised_amount: null },
    created_at: '2027-03-01T08:00:00Z', expires_at: '2027-03-08T08:00:00Z', received_device_id: 'd9',
  };
  await mount(<ShopCard businessId="b1" trade={trade} manage onChanged={jest.fn()} />);
  expect(screen.getByTestId('resell')).toBeTruthy();
  expect(screen.queryByTestId('complete-t1')).toBeNull();
});

it('opens trade-in notices and pushes in the right place', () => {
  expect(noticePath('tradein.shop_new', { business_id: 'b1' })).toBe('/biz/b1/trade-ins');
  expect(noticePath('tradein.offer', { trade_in_id: 't1' })).toBe('/trade-ins/t1');
  expect(safePath('/trade-ins/t1')).toBe('/trade-ins/t1');
  expect(safePath('/biz/b1/trade-ins')).toBe('/biz/b1/trade-ins');
});
