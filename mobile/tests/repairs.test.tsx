import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { noticePath } from '../src/features/requests/model';
import { TicketSection } from '../src/features/tickets/CustomerRepair';
import { ShopRepairScreen } from '../src/features/tickets/ShopRepairScreen';
import { canCancel, primaryStep, progress, warrantyUrl } from '../src/features/tickets/model';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));
jest.mock('../src/features/shop/PhotoStrip', () => ({ PhotoStrip: () => null }));

const res = (data: unknown, headers: Record<string, string> = {}) => Promise.resolve({ data, response: new Response(null, { status: 200, headers }) });
const ticket = (over: Record<string, unknown> = {}) => ({
  id: 't1', public_code: 'ABC123', request_id: 'r1', status: 'received', item: 'Phone screen', shop: { id: 'b1', name: 'Mugisha Repair', slug: 'm' },
  total_amount: 35000, currency: 'RWF', promised_ready_at: '2027-01-01T00:00:00Z', overdue: false, evidence_count: 0, approved_at: 'x',
  ready_at: null, collected_at: null, warranty: { days: 30, state: 'pending', starts_at: null, ends_at: null }, etag: '"v1"',
  walk_in: false, received_at: 'x', handed_over_at: null, collection_basis: null, cancel_reason: null, cancelled_at: null,
  events: [], evidence: [], next_steps: ['diagnosed', 'cancelled'], can_confirm_collection: false, can_cancel: false, review: null, can_review: false, review_blocker: null,
  ...over,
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

test('progress, next step and alert routing', () => {
  expect(progress('quote_approved')).toBe(0);
  expect(progress('collected')).toBe(1);
  expect(progress('cancelled')).toBe(0);
  expect(progress('parts_ordered')).toBe(progress('diagnosed'));
  expect(primaryStep(['parts_ordered', 'repaired', 'cancelled'])).toBe('repaired');
  expect(primaryStep(['cancelled'])).toBeNull();
  expect(canCancel(['cancelled'])).toBe(true);
  expect(warrantyUrl('A B')).toMatch(/\/w\/A%20B$/);
  expect(noticePath('ticket.opened', { business_id: 'b', ticket_id: 't' })).toBe('/biz/b/repair?ticketId=t');
  expect(noticePath('review.created', { business_id: 'b' })).toBe('/biz/b/reviews');
  expect(noticePath('ticket.ready', { request_id: 'r' })).toBe('/requests/r');
});

test('the shop moves a repair forward with the version it saw', async () => {
  const client = {
    GET: jest.fn(() => res(ticket(), { ETag: '"v1"' })),
    POST: jest.fn(() => res(ticket({ status: 'diagnosed' }))),
  };
  await renderWith(client, <ShopRepairScreen businessId="b1" ticketId="t1" />);
  await fireEvent.press(await screen.findByTestId('move-next'));
  await waitFor(() => expect(client.POST).toHaveBeenCalled());
  const [path, init] = client.POST.mock.calls[0] as unknown as [string, { params: { header: Record<string, string> }; body: { to: string } }];
  expect(path).toBe('/v1/businesses/{business_id}/tickets/{ticket_id}/transition');
  expect(init.params.header['If-Match']).toBe('"v1"');
  expect(init.body.to).toBe('diagnosed');
});

test('the customer confirms collection', async () => {
  const client = {
    GET: jest.fn(() => res(ticket({ status: 'ready', can_confirm_collection: true }))),
    POST: jest.fn(() => res(ticket({ status: 'collected', can_review: true }))),
  };
  await renderWith(client, <TicketSection requestId="r1" enabled />);
  await fireEvent.press(await screen.findByTestId('confirm-collection'));
  await waitFor(() => expect(screen.getByTestId('send-review')).toBeTruthy());
  expect((client.POST.mock.calls[0] as unknown as [string])[0]).toBe('/v1/me/tickets/{ticket_id}/confirm-collection');
});

test("nothing is shown before the quote is approved", async () => {
  const client = { GET: jest.fn(), POST: jest.fn() };
  await renderWith(client, <TicketSection requestId="r1" enabled={false} />);
  expect(screen.queryByTestId('ticket-section')).toBeNull();
  expect(client.GET).not.toHaveBeenCalled();
});
