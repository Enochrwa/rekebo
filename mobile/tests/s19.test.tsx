import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { Linking } from 'react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { AdminListingsScreen, canModerateListings } from '../src/features/market/AdminListings';
import { BrowseScreen } from '../src/features/market/Browse';
import { ListingScreen } from '../src/features/market/Detail';
import { SellScreen } from '../src/features/market/Sell';
import { noticePath } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';
import { safePath } from '../src/lib/push/paths';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

async function mount(ui: ReactElement, routes: Record<string, unknown>) {
  const POST = jest.fn((_path: string, _init?: unknown) => res({}));
  const client = { GET: jest.fn((path: string) => res(routes[path] ?? [])), POST, PUT: jest.fn(), DELETE: jest.fn() };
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

const checks = { powers_on: true, screen: 'flawless', body: 'light_marks', battery: 'good', functions: 'all_work' };
const listing = {
  id: 'l1', title: 'Used A14', price: 90000, currency: 'RWF', category_id: 'c1', category_name: 'Phones', model_name: null,
  declared: { grade: 'b', truth_label: 'reported', checks }, inspected: null, description: '', defects: '', parts_replaced: '', warranty_days: 30,
  photos: [], passport_code: null, published_at: null, confirmed_at: null,
  shop: { business_id: 's1', slug: 'duka', name: 'Duka', verification_tier: 'verified', area_name: null, contact_phone: '+250788000000', whatsapp_phone: null },
  status: 'published', device_id: 'd1', device_model_id: null, held_by_me: true, expired: false, expires_at: null, hidden: false, reports: ['scam'], sale_verified: false,
};

it('shows both grades to a buyer and calls the shop', async () => {
  const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined as never);
  await mount(<ListingScreen id="l1" />, { '/v1/public/listings/{listing_id}': listing });
  expect(await screen.findByText('Not inspected')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('call-shop'));
  expect(open).toHaveBeenCalledWith('tel:+250788000000');
});

it('sends a buyer report with its reason', async () => {
  const { POST } = await mount(<ListingScreen id="l1" />, { '/v1/public/listings/{listing_id}': listing });
  await fireEvent.press(await screen.findByTestId('report'));
  await fireEvent.press(screen.getByTestId('report-scam'));
  expect(POST.mock.calls[0]?.[1]).toMatchObject({ body: { reason: 'scam' } });
});

it('lists published devices for buyers', async () => {
  await mount(<BrowseScreen />, { '/v1/public/listings': { items: [listing], next_cursor: null } });
  expect(await screen.findByTestId('listing-l1')).toBeTruthy();
});

it('lets a shop mark a device sold', async () => {
  const { POST } = await mount(<SellScreen businessId="b1" />, {
    '/v1/businesses/{business_id}': { my_role: 'owner', verification_tier: 'basic' },
    '/v1/businesses/{business_id}/listings': { items: [listing], next_cursor: null },
  });
  await fireEvent.press(await screen.findByTestId('sold'));
  expect(POST.mock.calls[0]?.[0]).toBe('/v1/businesses/{business_id}/listings/{listing_id}/sold');
  expect(screen.queryByTestId('inspect')).toBeNull(); // not a verified shop
});

it('lets staff hide a reported listing, and only staff', async () => {
  const { POST } = await mount(<AdminListingsScreen />, { '/v1/admin/listings': { items: [listing], next_cursor: null }, '/v1/admin/listings/numbers': { published: 1, sold: 0, verified_sales: 0, target: 200, trade_ins_completed: 0 } });
  await fireEvent.press(await screen.findByTestId('hide'));
  expect(POST.mock.calls[0]?.[1]).toMatchObject({ params: { path: { listing_id: 'l1', decision: 'hide' } } });
  expect(canModerateListings(['moderator'])).toBe(true);
  expect(canModerateListings(['agent'])).toBe(false);
});

it('opens marketplace routes from a notification', () => {
  expect(noticePath('listing.hidden', { business_id: 'b1', listing_id: 'l1' })).toBe('/biz/b1/sell');
  expect(safePath('/biz/b1/sell')).toBe('/biz/b1/sell');
  expect(safePath('/market/abc')).toBe('/market/abc');
});
