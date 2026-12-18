import { messages } from '@rekebo/i18n';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { DevicePage, MyDevices } from '@/features/devices/devices';
import { deviceName, detailLines, emptyRegisterForm, healthBody, identifierLines, registerBody, type T } from '@/features/devices/lib';
import { ShopDeviceView } from '@/features/devices/shop-device';
import { navEntries } from '@/features/nav/app-nav';
import { fakeManager, ok, renderWith } from './helpers';

vi.mock('@/lib/public-client', () => ({ publicClient: () => ({}), apiLang: () => 'en' }));
vi.mock('qrcode', () => ({ default: { toDataURL: async () => 'data:image/png;base64,AAAA' } }));

const t: T = (key, values) => {
  let cur: unknown = messages.en;
  for (const p of key.split('.')) cur = (cur as Record<string, unknown>)?.[p];
  return String(cur).replace(/\{(\w+)\}/g, (_, k: string) => String(values?.[k] ?? ''));
};

const event = (over: Record<string, unknown> = {}) => ({
  id: 'e1', seq: 1, type: 'registered', truth_label: 'reported', occurred_at: '2027-02-01T00:00:00Z', recorded_by: 'user', shop: null,
  details: {}, corrected: false, hash: 'h', signature: 's', key_id: 'k', own: false, ...over,
});
const device = (over: Record<string, unknown> = {}) => ({
  id: 'd1', public_code: 'ABCD1234EFGH', public_url: 'https://rekebo.rw/p/ABCD1234EFGH', category: 'Smartphones', category_id: 'c1', brand: 'Tecno', model_name: 'Spark 10', model_id: null,
  nickname: null, imei_last4: '3809', serial_last4: null, status: 'active', provisional: false, public_history: true, acquired_on: null, acquired_from: null, price_amount: null, currency: 'RWF',
  receipt: null, notes: [], events: [event()], chain: { verified: true, events: 1, problem: null }, transfer_expires_at: null, ...over,
});

describe('passport helpers', () => {
  it('names a device by nickname, then brand and model, then its category', () => {
    expect(deviceName({ nickname: 'Mum phone', brand: 'Tecno', model_name: 'Spark', category: 'Phones' })).toBe('Mum phone');
    expect(deviceName({ nickname: null, brand: 'Tecno', model_name: 'Spark', category: 'Phones' })).toBe('Tecno Spark');
    expect(deviceName({ nickname: null, brand: null, model_name: null, category: 'Phones' })).toBe('Phones');
  });
  it('never shows more than the last four digits', () => {
    expect(identifierLines({ imei_last4: '3809', serial_last4: null }, t)).toEqual(['IMEI ending 3809']);
  });
  it('builds the request body without empty fields and clamps battery health', () => {
    const f = { ...emptyRegisterForm(), category_id: 'c1', imei: ' 356938035643809 ', price: '90000', battery_pct: '140', powers_on: true, screen: 'cracked' };
    expect(registerBody(f)).toEqual({ category_id: 'c1', imei: '356938035643809', price_amount: 90000, health: { powers_on: true, screen_state: 'cracked', battery_health_pct: 100 } });
    expect(healthBody(emptyRegisterForm())).toBeNull();
  });
  it('describes event facts in words', () => {
    const lines = detailLines({ details: { component: 'battery', part_grade: 'oem', evidence_photos: 2, customer_confirmed: true } } as never, t);
    expect(lines).toEqual(['Battery', 'OEM', '2 photos', 'Customer confirmed collection']);
  });
  it('has the same Passport copy shape in every language', () => {
    const keys = (o: unknown, p = ''): string[] => Object.entries(o as Record<string, unknown>).flatMap(([k, v]) => (typeof v === 'object' && v ? keys(v, `${p}${k}.`) : [`${p}${k}`]));
    const en = keys(messages.en.passport).sort();
    for (const l of ['rw', 'fr'] as const) expect(keys(messages[l].passport).sort()).toEqual(en);
  });
  it('puts My devices in the signed-in menu only', () => {
    expect(navEntries(['customer'], true, 0).map((e) => e.key)).toContain('devices');
    expect(navEntries(null, false, 0).map((e) => e.key)).not.toContain('devices');
  });
});

describe('MyDevices', () => {
  it('lists devices with last-four identifiers and a way to add one', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockResolvedValue(ok({ items: [{ ...device(), events: undefined }], next_cursor: null }));
    renderWith(<MyDevices />, m);
    expect(await screen.findByText('Tecno Spark 10')).toBeInTheDocument();
    expect(screen.getByText(/IMEI ending 3809/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Register a device' })).toHaveAttribute('href', '/me/devices/new');
  });
  it('invites the first registration when empty', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockResolvedValue(ok({ items: [], next_cursor: null }));
    renderWith(<MyDevices />, m);
    expect(await screen.findByText(/No devices yet/)).toBeInTheDocument();
  });
});

describe('DevicePage', () => {
  it('shows the verified chain, the honesty label and the QR code', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockImplementation(async (path: string) => (path.endsWith('share-grants') ? ok([]) : ok(device())));
    renderWith(<DevicePage id="d1" />, m);
    expect(await screen.findByText(/Verified: nothing has been changed/)).toBeInTheDocument();
    expect(screen.getByText('Reported by the owner or shop')).toBeInTheDocument();
    expect(await screen.findByAltText('QR code for this device')).toBeInTheDocument();
  });
  it('warns loudly when the history fails its check', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockImplementation(async (path: string) => (path.endsWith('share-grants') ? ok([]) : ok(device({ chain: { verified: false, events: 1, problem: 'hash' } }))));
    renderWith(<DevicePage id="d1" />, m);
    expect(await screen.findByText(/failed its check/)).toBeInTheDocument();
  });
  it('creates a transfer code and shows it once', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockImplementation(async (path: string) => (path.endsWith('share-grants') ? ok([]) : ok(device())));
    m.client.POST.mockResolvedValue(ok({ code: 'K7M2-9QXA', expires_at: '2027-02-03T00:00:00Z' }));
    renderWith(<DevicePage id="d1" />, m);
    fireEvent.click(await screen.findByRole('button', { name: 'Create transfer code' }));
    expect(await screen.findByTestId('transfer-code')).toHaveTextContent('K7M2-9QXA');
  });
});

describe('ShopDeviceView', () => {
  it('lets a shop with a job add to the history, and offers corrections only on its own entries', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    const d = { id: 'd1', public_code: 'X', category: 'Smartphones', brand: 'Tecno', model_name: 'Spark', imei_last4: null, can_record: true, chain: { verified: true, events: 2 },
      events: [event({ id: 'e2', seq: 2, type: 'part_replaced', own: true, recorded_by: 'business', details: { component: 'battery', part_grade: 'oem' } }), event()] };
    m.client.GET.mockResolvedValue(ok(d));
    m.client.POST.mockResolvedValue(ok(d));
    renderWith(<ShopDeviceView businessId="b1" deviceId="d1" />, m);
    expect(await screen.findByText('Add to the history')).toBeInTheDocument();
    expect(screen.getAllByText(/Correct this/)).toHaveLength(1);
    fireEvent.change(screen.getByLabelText('What happened'), { target: { value: 'part_replaced' } });
    fireEvent.change(screen.getByLabelText('Part grade'), { target: { value: 'oem' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add to history' }));
    await waitFor(() => expect(m.client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/devices/{device_id}/events', expect.objectContaining({ body: { type: 'part_replaced', component: 'screen', part_grade: 'oem', outcome: null } })));
  });
  it('is read-only when the shop has no job on it', async () => {
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockResolvedValue(ok({ id: 'd1', public_code: 'X', category: 'Smartphones', brand: null, model_name: null, imei_last4: null, can_record: false, chain: { verified: true, events: 0 }, events: [] }));
    renderWith(<ShopDeviceView businessId="b1" deviceId="d1" />, m);
    expect(await screen.findByText(/cannot add to it|but not add to it/)).toBeInTheDocument();
    expect(screen.queryByText('Add to the history')).toBeNull();
  });
});

describe('Sprint 6 loose ends', () => {
  it('lets staff restore a hidden review', async () => {
    const { ReportsQueue } = await import('@/features/admin/reports');
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockImplementation(async (_p: string, o: { params: { query: { status: string } } }) =>
      ok(_p === '/v1/admin/reports' && o.params.query.status === 'actioned'
        ? { items: [{ id: 'r1', subject_type: 'review', subject_id: 'rv1', reason: 'abuse', note: null, created_at: '2027-01-01T00:00:00Z', handled_at: '2027-01-02T00:00:00Z' }], next_cursor: null, open_count: 0 }
        : { items: [], next_cursor: null, open_count: 0 }));
    m.client.POST.mockResolvedValue(ok({}));
    renderWith(<ReportsQueue />, m);
    fireEvent.click(await screen.findByRole('button', { name: 'Restore the review' }));
    await waitFor(() => expect(m.client.POST).toHaveBeenCalledWith('/v1/admin/reviews/{review_id}/restore', { params: { path: { review_id: 'rv1' } } }));
  });
  it('lets a manager assign a technician', async () => {
    const { AssignTechnician } = await import('@/features/tickets/assign');
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockResolvedValue(ok([{ user_id: 'u1', is_me: true, role: 'manager', display_name: 'Me', phone_masked: null, since: 'x' }, { user_id: 'u2', is_me: false, role: 'technician', display_name: 'Eric', phone_masked: null, since: 'x' }]));
    m.client.POST.mockResolvedValue(ok({}));
    renderWith(<AssignTechnician businessId="b1" ticketId="t1" etag="e3" current={null} />, m);
    fireEvent.change(await screen.findByRole('combobox', { name: 'Technician' }), { target: { value: 'u2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Assign' }));
    await waitFor(() => expect(m.client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/tickets/{ticket_id}/assign', expect.objectContaining({ body: { technician_user_id: 'u2' } })));
  });
  it('shows nothing to a technician', async () => {
    const { AssignTechnician } = await import('@/features/tickets/assign');
    const m = fakeManager({}, { status: 'authenticated' });
    m.client.GET.mockResolvedValue(ok([{ user_id: 'u2', is_me: true, role: 'technician', display_name: 'Eric', phone_masked: null, since: 'x' }]));
    const { container } = renderWith(<AssignTechnician businessId="b1" ticketId="t1" etag="e3" current={null} />, m);
    await waitFor(() => expect(m.client.GET).toHaveBeenCalled());
    expect(container.querySelector('section')).toBeNull();
  });
});
