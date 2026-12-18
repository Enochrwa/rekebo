import { type AuthManager } from '@rekebo/api-client';
import { messages } from '@rekebo/i18n';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { AssignTechnician } from '../src/features/devices/AssignTechnician';
import { DeviceScreen, MyDevicesScreen } from '../src/features/devices/DevicesScreens';
import { deviceName, detailLines, emptyRegisterForm, healthBody, identifierLines, registerBody, type T } from '../src/features/devices/model';
import { LinkDevice, ShopDeviceView } from '../src/features/devices/RepairDevice';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn() }) }));
jest.mock('../src/features/shop/PhotoStrip', () => ({ PhotoStrip: () => null }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });
const t: T = (key, values) => {
  let cur: unknown = messages.en;
  for (const p of key.split('.')) cur = (cur as Record<string, unknown>)?.[p];
  return String(cur).replace(/\{(\w+)\}/g, (_, k: string) => String(values?.[k] ?? ''));
};
const event = (over: Record<string, unknown> = {}) => ({ id: 'e1', seq: 1, type: 'registered', truth_label: 'reported', occurred_at: '2027-02-01T00:00:00Z', recorded_by: 'user', shop: null, details: {}, corrected: false, hash: 'h', signature: 's', key_id: 'k', own: false, ...over });
const device = (over: Record<string, unknown> = {}) => ({
  id: 'd1', public_code: 'ABCD1234EFGH', public_url: 'https://rekebo.rw/p/ABCD1234EFGH', category: 'Smartphones', category_id: 'c1', brand: 'Tecno', model_name: 'Spark 10', model_id: null,
  nickname: null, imei_last4: '3809', serial_last4: null, status: 'active', provisional: false, public_history: true, receipt: null, notes: [], events: [event()],
  chain: { verified: true, events: 1, problem: null }, transfer_expires_at: null, ...over,
});

function renderWith(client: unknown, ui: ReactElement) {
  const auth = { getState: () => ({ status: 'authenticated', user: null, offline: false }), subscribe: () => () => undefined, restore: jest.fn(), client } as unknown as AuthManager;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { gcTime: Infinity } } });
  return render(
    <I18nProvider initial="en">
      <QueryClientProvider client={qc}><AuthProvider manager={auth}>{ui}</AuthProvider></QueryClientProvider>
    </I18nProvider>,
  );
}

test('names, identifiers and request bodies', () => {
  expect(deviceName({ nickname: 'Mum phone', brand: 'Tecno', model_name: 'Spark', category: 'Phones' })).toBe('Mum phone');
  expect(deviceName({ nickname: null, brand: null, model_name: null, category: 'Phones' })).toBe('Phones');
  expect(identifierLines({ imei_last4: '3809', serial_last4: 'CD34' }, t)).toEqual(['IMEI ending 3809', 'Serial ending CD34']);
  const f = { ...emptyRegisterForm(), category_id: 'c1', imei: ' 356938035643809 ', battery_pct: '140', powers_on: true };
  expect(registerBody(f)).toEqual({ category_id: 'c1', imei: '356938035643809', health: { powers_on: true, battery_health_pct: 100 } });
  expect(healthBody(emptyRegisterForm())).toBeNull();
  expect(detailLines({ details: { component: 'battery', part_grade: 'oem', evidence_photos: 2 } } as never, t)).toEqual(['Battery', 'OEM', '2 photos']);
});

test('lists my devices with last-four identifiers', async () => {
  const client = { GET: jest.fn(() => res({ items: [{ ...device(), events: undefined }], next_cursor: null })) };
  await renderWith(client, <MyDevicesScreen />);
  expect(await screen.findByText('Tecno Spark 10')).toBeTruthy();
  expect(screen.getByText(/IMEI ending 3809/)).toBeTruthy();
  expect(screen.getByTestId('register-device')).toBeTruthy();
});

test('shows the chain verdict, the honesty label and the QR code, and creates a transfer code', async () => {
  const client = {
    GET: jest.fn((path: string) => res(path.endsWith('share-grants') ? [] : device())),
    POST: jest.fn(() => res({ code: 'K7M2-9QXA', expires_at: '2027-02-03T00:00:00Z' })),
  };
  await renderWith(client, <DeviceScreen id="d1" />);
  expect(await screen.findByText(/Verified: nothing has been changed/)).toBeTruthy();
  expect(screen.getByText(/Reported by the owner or shop/)).toBeTruthy();
  expect(screen.getByTestId('qr-code')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('start-transfer'));
  expect(await screen.findByText(/K7M2-9QXA/)).toBeTruthy();
});

test('a failed chain is shown as a warning', async () => {
  const client = { GET: jest.fn((path: string) => res(path.endsWith('share-grants') ? [] : device({ chain: { verified: false, events: 1, problem: 'hash' } }))) };
  await renderWith(client, <DeviceScreen id="d1" />);
  expect(await screen.findByText(/failed its check/)).toBeTruthy();
});

test('links a repair to one of my devices', async () => {
  const client = {
    GET: jest.fn((path: string) => res(path.includes('/device') && path.includes('requests') ? { device: null, recorded: false } : { items: [{ ...device(), events: undefined }], next_cursor: null })),
    PUT: jest.fn(() => res({ device: { id: 'd1', nickname: null, brand: 'Tecno', model_name: 'Spark 10', category: 'Smartphones' }, recorded: true })),
  };
  await renderWith(client, <LinkDevice requestId="r1" />);
  await fireEvent.press(await screen.findByTestId('link-d1'));
  await waitFor(() => expect(client.PUT).toHaveBeenCalledWith('/v1/me/requests/{request_id}/device', expect.objectContaining({ body: { device_id: 'd1' } })));
});

test('a shop with a job adds a part replacement; one without can only read', async () => {
  const d = { id: 'd1', category: 'Smartphones', brand: 'Tecno', model_name: 'Spark', imei_last4: null, can_record: true, chain: { verified: true, events: 1 }, events: [event()] };
  const client = { GET: jest.fn(() => res(d)), POST: jest.fn(() => res(d)) };
  await renderWith(client, <ShopDeviceView businessId="b1" deviceId="d1" />);
  await fireEvent.press(await screen.findByTestId('type-part_replaced'));
  expect(screen.getByTestId('add-device-event').props.accessibilityState.disabled).toBe(true);
  await fireEvent.press(screen.getByText('OEM'));
  await fireEvent.press(screen.getByTestId('add-device-event'));
  await waitFor(() => expect(client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/devices/{device_id}/events', expect.objectContaining({ body: { type: 'part_replaced', component: 'screen', part_grade: 'oem', outcome: null } })));

  const ro = { GET: jest.fn(() => res({ ...d, can_record: false })) };
  await renderWith(ro, <ShopDeviceView businessId="b1" deviceId="d1" />);
  expect(await screen.findByText(/but not add to it/)).toBeTruthy();
});

test('only a manager can assign a technician', async () => {
  const members = (role: string) => [{ user_id: 'u1', is_me: true, role, display_name: 'Me', phone_masked: null }, { user_id: 'u2', is_me: false, role: 'technician', display_name: 'Eric', phone_masked: null }];
  const client = { GET: jest.fn(() => res(members('manager'))), POST: jest.fn(() => res({})) };
  await renderWith(client, <AssignTechnician businessId="b1" ticketId="t1" etag='"v3"' current={null} />);
  await fireEvent.press(await screen.findByTestId('tech-u2'));
  await fireEvent.press(screen.getByTestId('assign-save'));
  await waitFor(() => expect(client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/tickets/{ticket_id}/assign', expect.objectContaining({ body: { technician_user_id: 'u2' } })));
});

test('a technician sees no assignment card', async () => {
  const tech = { GET: jest.fn(() => res([{ user_id: 'u2', is_me: true, role: 'technician', display_name: 'Eric', phone_masked: null }])) };
  await renderWith(tech, <AssignTechnician businessId="b1" ticketId="t1" etag='"v3"' current={null} />);
  await waitFor(() => expect(tech.GET).toHaveBeenCalled());
  expect(screen.queryByTestId('assign-technician')).toBeNull();
});
