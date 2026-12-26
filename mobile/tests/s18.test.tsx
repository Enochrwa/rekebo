import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { AdminCommissionScreen } from '../src/features/commission/Admin';
import { cut, month } from '../src/features/commission/model';
import { CommissionTerms, TicketCommission } from '../src/features/commission/Shop';
import { noticePath } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';
import { safePath } from '../src/lib/push/paths';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

async function mount(ui: ReactElement, routes: (path: string) => unknown) {
  const POST = jest.fn((path: string, _init?: unknown) => res(routes(path)));
  const client = { GET: jest.fn((path: string) => res(routes(path))), POST, PUT: jest.fn() };
  const state = () => ({ status: 'authenticated', user: { roles: ['admin'] } });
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

it('rounds down and counts months back across the new year', () => {
  expect(cut(1999, 200)).toBe(39);
  const now = new Date('2026-12-31T22:30:00Z');
  expect([month(0, now), month(1, now)]).toEqual(['2027-01', '2026-12']);
});

it('accepts exactly the terms on screen', async () => {
  const { POST } = await mount(<CommissionTerms businessId="b1" />, () => ({ enabled: true, rate_bps: 200, version: '2026-12', accepted: false, accepted_at: null, can_accept: true }));
  await fireEvent.press(await screen.findByTestId('accept-terms'));
  await waitFor(() => expect(POST).toHaveBeenCalled());
  expect((POST.mock.calls[0]![1] as { body: unknown }).body).toEqual({ version: '2026-12', rate_bps: 200 });
});

it('sends a challenge only with an explanation', async () => {
  const { POST } = await mount(<TicketCommission businessId="b1" ticketId="t1" />, () => ({ attribution: 'platform', basis: 'rekebo_request', rate_bps: 200, charged: 40, terms_required: false, can_challenge: true, review: null }));
  await fireEvent.press(await screen.findByTestId('challenge'));
  await fireEvent.press(screen.getByTestId('send-challenge'));
  expect(POST).not.toHaveBeenCalled();
  await fireEvent.changeText(screen.getByLabelText(/Explain/), 'Comes to us every month');
  await fireEvent.press(screen.getByTestId('send-challenge'));
  await waitFor(() => expect(POST).toHaveBeenCalled());
});

it('shows the gate to staff without claiming a pass on thin data', async () => {
  await mount(<AdminCommissionScreen />, (path) => {
    if (path.endsWith('stage-gate')) return { passed: false, checks: [{ key: 'completion', status: 'not_enough_data', value: null, target: 90, sample: 3 }] };
    if (path.endsWith('reviews')) return [];
    if (path.endsWith('audit')) return { checked: 0, faults: 0, problems: [] };
    return { month: '2026-12', enabled: false, rate_bps: 200, totals: { gross: 0, commission: 0, rebated: 0, refunded: 0, net: 0 }, shops: [] };
  });
  expect(await screen.findByText(/Not enough data/)).toBeTruthy();
  expect(screen.getByText('Not ready yet.')).toBeTruthy();
});

it('opens only known routes from notices and pushes', () => {
  expect(noticePath('commission.rejected', { business_id: 'b1', ticket_id: 't1' })).toBe('/biz/b1/repair?ticketId=t1');
  expect(safePath('/biz/b1/payouts')).toBe('/biz/b1/payouts');
  expect(safePath('/admin/commission')).toBeNull();
});
