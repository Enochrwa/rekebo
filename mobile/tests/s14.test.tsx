import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { Linking } from 'react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { AdminSuppliersScreen, canManageSuppliers } from '../src/features/parts/AdminSuppliers';
import { PartsRadarScreen } from '../src/features/parts/Radar';
import { SupplierScreen } from '../src/features/parts/Supplier';
import { NoticesScreen } from '../src/features/requests/NoticesScreen';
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

const found = {
  id: 'p1', category_name: 'Screens', title: 'A14 display', brand: null, part_grade: 'oem', price: 18000, currency: 'RWF', stock_qty: 3, warranty_days: 30,
  last_confirmed_at: new Date().toISOString(), freshness: 'fresh', models: [], reported: 0,
  supplier: { business_id: 's1', slug: 'kigali-parts', name: 'Kigali Parts', verification_tier: 'verified', area_name: null, contact_phone: '+250788000000', whatsapp_phone: null, delivers: true, delivery_note: '', distance_m: 2400 },
};

it('finds a part and calls the supplier', async () => {
  const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined as never);
  await mount(<PartsRadarScreen businessId="b1" />, { '/v1/businesses/{business_id}/parts-search': { items: [found], next_cursor: null } });
  await fireEvent.changeText(screen.getByTestId('part-query'), 'A14');
  await fireEvent.press(screen.getByTestId('part-search'));
  await fireEvent.press(await screen.findByTestId('call-p1'));
  expect(open).toHaveBeenCalledWith('tel:+250788000000');
});

it('lets a supplier confirm a listing', async () => {
  const { POST } = await mount(<SupplierScreen businessId="b1" />, {
    '/v1/businesses/{business_id}': { my_role: 'owner' },
    '/v1/businesses/{business_id}/supplier': { status: 'approved', about: 'Screens in town', delivers: false, delivery_note: '' },
    '/v1/businesses/{business_id}/parts': { items: [{ ...found, category_id: 'c1', sku: null, reports: ['wrong_price'] }], next_cursor: null },
  });
  await fireEvent.press(await screen.findByTestId('confirm-p1'));
  expect(POST.mock.calls[0]?.[0]).toBe('/v1/businesses/{business_id}/parts/{part_id}/confirm');
  expect(screen.getByText(/Reported: Price is different/)).toBeTruthy();
});

it('sends the chosen reason when staff refuse a supplier', async () => {
  const row = { id: 'a1', business_id: 's1', business_name: 'Kigali Parts', slug: 'k', verification_tier: 'basic', contact_phone: null, status: 'pending', about: 'We sell screens' };
  const { POST } = await mount(<AdminSuppliersScreen />, { '/v1/admin/suppliers': { items: [row], next_cursor: null } });
  await fireEvent.press(await screen.findByTestId('why-incomplete'));
  await fireEvent.press(screen.getByTestId('reject-a1'));
  expect(POST.mock.calls[0]?.[1]).toMatchObject({ body: { action: 'reject', reason: 'incomplete' } });
});

it('fills the date and target of billing notices', async () => {
  const note = (id: string, kind: string, params: Record<string, unknown>) => ({ id, kind, params, read: true, created_at: '2026-12-23T00:00:00Z' });
  await mount(<NoticesScreen />, {
    '/v1/me/notifications': { items: [note('1', 'billing.pilot_ending', { date: '2027-01-15' }), note('2', 'billing.proof_credit', { count: 1, target: 3 })], next_cursor: null },
    '/v1/me/notification-preferences': { opted_in: [], topics: [], topics_off: [], channel_order: ['whatsapp', 'sms'], quiet_start_min: 0, quiet_end_min: 0 },
  });
  expect(await screen.findByText(/The pilot plan ends on .*2027/)).toBeTruthy();
  expect(screen.getByText('Free month: 1 of 3 enquiries arrived')).toBeTruthy();
});

it('routes parts alerts and guards the staff entry', () => {
  expect(noticePath('parts.confirm_due', { business_id: 'b1' })).toBe('/biz/b1/supplier');
  expect(safePath('/biz/b1/supplier')).toBe('/biz/b1/supplier');
  expect(canManageSuppliers(['agent'])).toBe(false);
});
