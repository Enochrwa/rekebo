import { ApiError, type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { ClaimsCard } from '../src/features/claims/ClaimsCard';
import { FindScreen } from '../src/features/find/FindScreen';
import { QrScreen } from '../src/features/find/QrScreen';
import { ShopDetailScreen } from '../src/features/find/ShopDetailScreen';
import { PremisesForm } from '../src/features/agent/PremisesForm';
import { CatalogueScreen } from '../src/features/shop/CatalogueScreen';
import { TemplateFlowScreen } from '../src/features/shop/TemplateFlowScreen';
import { VerificationScreen } from '../src/features/shop/VerificationScreen';
import { AuthProvider } from '../src/auth/auth-provider';
import { I18nProvider } from '../src/lib/i18n';

const mockPush = jest.fn();
const mockBack = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({ push: mockPush, back: mockBack, replace: jest.fn() }),
  useLocalSearchParams: () => ({}),
}));
jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-camera', () => ({ CameraView: () => null, useCameraPermissions: () => [{ granted: false, canAskAgain: true }, jest.fn()] }));
const mockPosition = jest.fn();
jest.mock('../src/lib/device', () => ({
  getPosition: (...a: unknown[]) => mockPosition(...a),
  takePhoto: jest.fn(async () => ({ ok: false, reason: 'cancelled' })),
  pickPhoto: jest.fn(async () => ({ ok: false, reason: 'cancelled' })),
}));

const res = (status = 200) => new Response(null, { status });
const ok = (data: unknown, status = 200) => ({ data, response: res(status) });
const fail = (code: string, status: number, extra: Record<string, unknown> = {}) => ({ error: { code, ...extra }, response: res(status) });

type Handler = (path: string, init?: { params?: { query?: Record<string, unknown>; path?: Record<string, string> }; body?: unknown }) => unknown;

function makeAuth(handlers: { GET?: Handler; POST?: Handler; PUT?: Handler; DELETE?: Handler }) {
  const wrap = (h?: Handler) => jest.fn(async (path: string, init?: Parameters<Handler>[1]) => (h ? h(path, init) : ok({})));
  const client = { GET: wrap(handlers.GET), POST: wrap(handlers.POST), PUT: wrap(handlers.PUT), DELETE: wrap(handlers.DELETE), PATCH: wrap() };
  const state = { status: 'authenticated', user: { id: 'u', roles: [] }, offline: false };
  return { getState: () => state, subscribe: () => () => undefined, restore: jest.fn(), client } as unknown as AuthManager & { client: typeof client };
}

const clients: QueryClient[] = [];
// Screens set long gcTimes for flaky-network caching; clear them so no timer outlives the test.
afterEach(() => clients.splice(0).forEach((c) => c.clear()));

function renderWith(auth: AuthManager, ui: ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  clients.push(qc);
  return render(
    <I18nProvider initial="en">
      <QueryClientProvider client={qc}>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </QueryClientProvider>
    </I18nProvider>,
  );
}

const shop = (over: Record<string, unknown> = {}) => ({
  id: 's1', slug: 'fix-it', name: 'Fix It Remera', verification_tier: 'verified', area_name: 'Gasabo', address_hint: 'Near the market',
  categories: ['Phones'], logo: null, location: { lat: -1.9, lng: 30.1 }, contact_phone: '0788123456', whatsapp_phone: null,
  distance_m: 850, distance_is_approximate: true, score: 1,
  matched_items: [{ id: 'i1', title: 'Tecno screen', type: 'part', price_min: 25000, price_max: 30000, freshness: 'fresh' }],
  ...over,
});

const searchHandler = (pages: { shops: unknown[]; next_cursor: string | null }[]): Handler => {
  let n = 0;
  return (path, init) => {
    if (path === '/v1/public/search') {
      const cursor = init?.params?.query?.['cursor'];
      return ok(cursor ? pages[1] : pages[Math.min(n++, 0)]);
    }
    return ok([]);
  };
};

beforeEach(() => {
  jest.clearAllMocks();
});

describe('Find', () => {
  test('shows result cards with tier, approximate distance, price and freshness', async () => {
    const auth = makeAuth({ GET: searchHandler([{ shops: [shop()], next_cursor: null }]) });
    await renderWith(auth, <FindScreen />);
    expect(await screen.findByText('Fix It Remera')).toBeTruthy();
    expect(screen.getByText('Verified')).toBeTruthy();
    expect(screen.getByText('850 m (approx.)')).toBeTruthy();
    expect(screen.getByText('Tecno screen · 25,000–30,000 RWF')).toBeTruthy();
    expect(screen.getByText('Price confirmed recently')).toBeTruthy();
    const first = auth.client.GET.mock.calls.find((c) => c[0] === '/v1/public/search')!;
    expect(first[1]).toMatchObject({ params: { query: { sort: 'relevance', limit: 20 } } });
  });

  test('search text and tier filter go to the API; empty state is shown', async () => {
    const auth = makeAuth({ GET: (p) => (p === '/v1/public/search' ? ok({ shops: [], terms: [], next_cursor: null }) : ok([])) });
    await renderWith(auth, <FindScreen />);
    expect(await screen.findByText('No shops found')).toBeTruthy();
    await fireEvent.changeText(screen.getByLabelText('Search shops and items'), ' screen ');
    await fireEvent.press(screen.getByTestId('search-go'));
    await fireEvent.press(screen.getByTestId('toggle-filters'));
    await fireEvent.press(screen.getByTestId('tier-trusted'));
    await waitFor(() => {
      const queries = auth.client.GET.mock.calls.filter((c) => c[0] === '/v1/public/search').map((c) => c[1]?.params?.query);
      expect(queries.at(-1)).toMatchObject({ q: 'screen', min_tier: 'trusted' });
    });
  });

  test('"near me" denied shows a friendly note and keeps searching without coordinates', async () => {
    mockPosition.mockResolvedValue({ ok: false, reason: 'denied' });
    const auth = makeAuth({ GET: searchHandler([{ shops: [shop({ distance_m: null })], next_cursor: null }]) });
    await renderWith(auth, <FindScreen />);
    await screen.findByText('Fix It Remera');
    await fireEvent.press(screen.getByTestId('near-me'));
    expect(await screen.findByText(/Location is off/)).toBeTruthy();
    const queries = auth.client.GET.mock.calls.filter((c) => c[0] === '/v1/public/search');
    expect(queries.every((c) => !('lat' in (c[1]?.params?.query ?? {})))).toBe(true);
  });

  test('"near me" granted sends coordinates and sorts by distance', async () => {
    mockPosition.mockResolvedValue({ ok: true, coords: { lat: -1.9441, lng: 30.0619 }, accuracyM: 20 });
    const auth = makeAuth({ GET: searchHandler([{ shops: [shop()], next_cursor: null }]) });
    await renderWith(auth, <FindScreen />);
    await screen.findByText('Fix It Remera');
    await fireEvent.press(screen.getByTestId('near-me'));
    await waitFor(() => {
      const last = auth.client.GET.mock.calls.filter((c) => c[0] === '/v1/public/search').at(-1)![1];
      expect(last?.params?.query).toMatchObject({ lat: -1.9441, lng: 30.0619, sort: 'distance' });
    });
  });

  test('network failure shows a retry that recovers', async () => {
    let calls = 0;
    const auth = makeAuth({
      GET: (p) => {
        if (p !== '/v1/public/search') return ok([]);
        if (calls++ === 0) throw new TypeError('Network request failed');
        return ok({ shops: [shop()], terms: [], next_cursor: null });
      },
    });
    await renderWith(auth, <FindScreen />);
    expect(await screen.findByText(/No connection/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('retry'));
    expect(await screen.findByText('Fix It Remera')).toBeTruthy();
  });

  test('cursor pagination loads the next page', async () => {
    const auth = makeAuth({
      GET: searchHandler([
        { shops: [shop()], next_cursor: 'C2' },
        { shops: [shop({ id: 's2', slug: 'second', name: 'Second Shop' })], next_cursor: null },
      ]),
    });
    await renderWith(auth, <FindScreen />);
    await screen.findByText('Fix It Remera');
    await fireEvent.press(await screen.findByTestId('load-more'));
    expect(await screen.findByText('Second Shop')).toBeTruthy();
    const withCursor = auth.client.GET.mock.calls.find((c) => c[1]?.params?.query?.['cursor'] === 'C2');
    expect(withCursor).toBeTruthy();
  });

  test('opening a card navigates to the public shop', async () => {
    const auth = makeAuth({ GET: searchHandler([{ shops: [shop()], next_cursor: null }]) });
    await renderWith(auth, <FindScreen />);
    await fireEvent.press(await screen.findByTestId('shop-fix-it'));
    expect(mockPush).toHaveBeenCalledWith('/s/fix-it');
  });
});

describe('Shop detail and QR', () => {
  test('detail shows catalogue items with freshness chips', async () => {
    const auth = makeAuth({
      GET: (p) =>
        p === '/v1/public/businesses/{slug}'
          ? ok({ slug: 'fix-it', name: 'Fix It Remera', verification_tier: 'basic', area: { name: 'Gasabo' }, address_hint: null, description: 'Phone repairs', contact_phone: '0788123456', whatsapp_phone: null })
          : ok({ next_cursor: null, items: [{ id: 'i1', type: 'part', title: 'Tecno screen', price_min: 25000, price_max: null, currency: 'RWF', in_stock: true, freshness: 'stale', last_confirmed_at: new Date(Date.now() - 40 * 864e5).toISOString() }] }),
    });
    await renderWith(auth, <ShopDetailScreen slug="fix-it" />);
    expect(await screen.findByText('Fix It Remera')).toBeTruthy();
    expect(await screen.findByText('Tecno screen')).toBeTruthy();
    expect(screen.getByText('25,000 RWF')).toBeTruthy();
    expect(screen.getByText(/Price may be out of date/)).toBeTruthy();
  });

  test('typed code is validated locally, then resolved to the shop', async () => {
    const auth = makeAuth({ GET: () => ok({ slug: 'fix-it' }) });
    await renderWith(auth, <QrScreen />);
    await fireEvent.changeText(screen.getByLabelText('Shop code'), 'ABC');
    await fireEvent.press(screen.getByTestId('qr-open'));
    expect(await screen.findByText(/does not look right/)).toBeTruthy();
    expect(auth.client.GET).not.toHaveBeenCalled();
    await fireEvent.changeText(screen.getByLabelText('Shop code'), 'k7m2-q9xa');
    await fireEvent.press(screen.getByTestId('qr-open'));
    await waitFor(() => expect(mockPush).toHaveBeenCalledWith('/s/fix-it'));
    expect(auth.client.GET).toHaveBeenCalledWith('/v1/public/qr/{code}', { params: { path: { code: 'K7M2Q9XA' } } });
  });

  test('unknown code shows a friendly message', async () => {
    const auth = makeAuth({ GET: () => fail('qr_kit.not_found', 404) });
    await renderWith(auth, <QrScreen />);
    await fireEvent.changeText(screen.getByLabelText('Shop code'), 'K7M2Q9XA');
    await fireEvent.press(screen.getByTestId('qr-open'));
    expect(await screen.findByText('No shop found for that code.')).toBeTruthy();
  });
});

describe('Owner dashboard', () => {
  const item = (over: Record<string, unknown> = {}) => ({
    id: 'it1', business_id: 'b1', type: 'product', category: { id: 'c', slug: 'c', name: 'C' }, title: 'Charger', description: null, lang: 'en',
    price_min: 3000, price_max: null, currency: 'RWF', grade: null, stock: 4, status: 'active', last_confirmed_at: '2026-12-01T00:00:00Z', freshness: 'ok',
    photos: [], attributes: {}, template_id: null, created_at: '', updated_at: '', ...over,
  });

  test('"still correct", stock edit and confirm-all call the right endpoints', async () => {
    const auth = makeAuth({
      GET: () => ok({ items: [item()], next_cursor: null }),
      POST: (p) => (p.endsWith('confirm-all') ? ok({ confirmed: 3 }) : ok(item())),
      PUT: () => ok(item({ stock: 9 })),
    });
    await renderWith(auth, <CatalogueScreen businessId="b1" />);
    expect(await screen.findByText('Charger')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('confirm-it1'));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/items/{item_id}/confirm', { params: { path: { business_id: 'b1', item_id: 'it1' } } }));
    await fireEvent.changeText(screen.getByTestId('stock-it1'), '9');
    await fireEvent.press(screen.getByTestId('save-stock-it1'));
    await waitFor(() => expect(auth.client.PUT).toHaveBeenCalledWith('/v1/businesses/{business_id}/items/{item_id}/stock', expect.objectContaining({ body: { stock: 9 } })));
    await fireEvent.press(screen.getByTestId('confirm-all'));
    expect(await screen.findByText('Confirmed 3 items.')).toBeTruthy();
  });

  test('archive needs a second tap', async () => {
    const auth = makeAuth({ GET: () => ok({ items: [item()], next_cursor: null }), DELETE: () => ok(undefined, 204) });
    await renderWith(auth, <CatalogueScreen businessId="b1" />);
    await fireEvent.press(await screen.findByTestId('archive-it1'));
    expect(auth.client.DELETE).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('archive-yes-it1'));
    await waitFor(() => expect(auth.client.DELETE).toHaveBeenCalledTimes(1));
  });

  const template = {
    id: 't1', slug: 'phone-screen', category: { id: 'c1', slug: 'c', name: 'Phone repair' }, type: 'service', grade: null,
    title_pattern: '{brand} {model} screen replacement',
    fields: [
      { key: 'brand', kind: 'select', required: true, label: 'Brand', options: ['Tecno', 'Samsung'] },
      { key: 'model', kind: 'text', required: true, label: 'Model' },
    ],
  };

  test('template flow validates answers, previews the title and posts from-template', async () => {
    const auth = makeAuth({ GET: () => ok([template]), POST: () => ok({ id: 'new' }, 201) });
    await renderWith(auth, <TemplateFlowScreen businessId="b1" />);
    await fireEvent.press(await screen.findByTestId('tpl-phone-screen'));
    await fireEvent.press(screen.getByTestId('tpl-submit'));
    expect(await screen.findAllByText('This answer is required.')).toHaveLength(2);
    expect(auth.client.POST).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('opt-brand-Tecno'));
    await fireEvent.changeText(screen.getByTestId('field-model'), 'Spark 10');
    expect(screen.getByTestId('title-preview').props.children).toBe('Tecno Spark 10 screen replacement');
    await fireEvent.changeText(screen.getByTestId('tpl-min'), '25000');
    await fireEvent.press(screen.getByTestId('tpl-submit'));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledTimes(1));
    const [path, init] = auth.client.POST.mock.calls[0]!;
    expect(path).toBe('/v1/businesses/{business_id}/items/from-template');
    expect(init?.body).toMatchObject({ template_id: 't1', answers: { brand: 'Tecno', model: 'Spark 10' }, price_min: 25000, price_max: null, photo_media_ids: [] });
    expect(init?.body).not.toHaveProperty('stock');
  });

  test('plan limit error is shown in plain language', async () => {
    const auth = makeAuth({ GET: () => ok([template]), POST: () => fail('entitlement.limit_reached', 403, { limit: 100 }) });
    await renderWith(auth, <TemplateFlowScreen businessId="b1" />);
    await fireEvent.press(await screen.findByTestId('tpl-phone-screen'));
    await fireEvent.press(screen.getByTestId('opt-brand-Tecno'));
    await fireEvent.changeText(screen.getByTestId('field-model'), 'Spark');
    await fireEvent.press(screen.getByTestId('tpl-submit'));
    expect(await screen.findByText(/reached the limit of your plan/)).toBeTruthy();
  });

  test('the agent flow uses the agent endpoint', async () => {
    const auth = makeAuth({ GET: () => ok([template]), POST: () => ok({ id: 'new' }, 201) });
    await renderWith(auth, <TemplateFlowScreen businessId="b1" agent />);
    await fireEvent.press(await screen.findByTestId('tpl-phone-screen'));
    await fireEvent.press(screen.getByTestId('opt-brand-Tecno'));
    await fireEvent.changeText(screen.getByTestId('field-model'), 'Spark');
    await fireEvent.press(screen.getByTestId('tpl-submit'));
    await waitFor(() => expect(auth.client.POST.mock.calls[0]![0]).toBe('/v1/agent/businesses/{business_id}/items/from-template'));
  });
});

describe('Verification', () => {
  test('explains the badge is awarded by a person and blocks submit under 2 photos', async () => {
    const auth = makeAuth({ GET: () => ok({ tier: 'basic', tier_since: '2026-11-01T00:00:00Z', open_request: null, requests: [], events: [] }) });
    await renderWith(auth, <VerificationScreen businessId="b1" />);
    expect(await screen.findByText(/awarded by a person/)).toBeTruthy();
    expect(screen.getByText(/cannot be bought/)).toBeTruthy();
    expect(screen.getByTestId('verification-submit').props.accessibilityState?.disabled).toBe(true);
  });

  test('an open request can be withdrawn', async () => {
    const auth = makeAuth({
      GET: () => ok({ tier: 'basic', tier_since: null, open_request: { id: 'r1', requested_tier: 'verified', status: 'pending', source: 'owner', created_at: '2026-12-01T00:00:00Z', evidence_count: 3, decision_reason: null, decision_note: null, qa_state: null }, requests: [], events: [] }),
      DELETE: () => ok(undefined, 204),
    });
    await renderWith(auth, <VerificationScreen businessId="b1" />);
    await fireEvent.press(await screen.findByTestId('withdraw'));
    await waitFor(() => expect(auth.client.DELETE).toHaveBeenCalledTimes(1));
  });
});

describe('Claims', () => {
  const future = (days: number) => new Date(Date.now() + days * 864e5).toISOString();
  test('is hidden when there are no claims', async () => {
    const auth = makeAuth({ GET: () => ok([]) });
    await renderWith(auth, <ClaimsCard />);
    await waitFor(() => expect(auth.client.GET).toHaveBeenCalled());
    expect(screen.queryByTestId('claims-card')).toBeNull();
  });
  test('accept goes to the shop dashboard; decline just refreshes', async () => {
    const claims = [{ id: 'c1', business_id: 'b1', business_name: 'Fix It', business_slug: 'fix-it', expires_at: future(5), created_at: '' }];
    const auth = makeAuth({ GET: () => ok(claims), POST: (p) => (p.endsWith('accept') ? ok({ business_id: 'b1' }) : ok(undefined, 204)) });
    await renderWith(auth, <ClaimsCard />);
    expect(await screen.findByText('Fix It')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('accept-c1'));
    await waitFor(() => expect(mockPush).toHaveBeenCalledWith('/biz/b1'));
    mockPush.mockClear();
    await fireEvent.press(screen.getByTestId('decline-c1'));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/me/claims/{claim_id}/decline', expect.anything()));
    expect(mockPush).not.toHaveBeenCalled();
  });
});

describe('Premises form', () => {
  test('blocks a pass without 3 photos, consent and GPS (nothing is sent)', async () => {
    const auth = makeAuth({});
    await renderWith(auth, <PremisesForm businessId="b1" />);
    await fireEvent.press(screen.getByTestId('prem-submit'));
    expect(await screen.findByText('Take at least 3 photos with the camera.')).toBeTruthy();
    expect(screen.getByText('The owner must agree before you can pass this shop.')).toBeTruthy();
    expect(screen.getByText('Capture your GPS position first.')).toBeTruthy();
    expect(auth.client.POST).not.toHaveBeenCalled();
  });

  test('a follow-up visit with a GPS fix is sent; server failures are translated', async () => {
    mockPosition.mockResolvedValue({ ok: true, coords: { lat: -1.95, lng: 30.06 }, accuracyM: 8 });
    const auth = makeAuth({
      POST: () => fail('validation.failed', 422, { errors: [{ field: 'result', code: 'premises.too_far' }] }),
    });
    await renderWith(auth, <PremisesForm businessId="b1" />);
    await fireEvent.press(screen.getByTestId('result-follow_up'));
    await fireEvent.press(screen.getByTestId('prem-gps'));
    await screen.findByText('GPS captured (tap to redo)');
    await fireEvent.press(screen.getByTestId('prem-submit'));
    expect(await screen.findByText(/too far from the shop pin/)).toBeTruthy();
    const [path, init] = auth.client.POST.mock.calls[0]!;
    expect(path).toBe('/v1/agent/businesses/{business_id}/verify-premises');
    expect(init?.body).toMatchObject({ result: 'follow_up', visit_lat: -1.95, visit_lng: 30.06, owner_consented: false });
    expect(Object.keys((init?.body as { checklist: object }).checklist)).toHaveLength(5);
  });
});

test('ApiError is what the fake server errors become', () => {
  expect(new ApiError(404, 'x')).toBeInstanceOf(Error);
});
