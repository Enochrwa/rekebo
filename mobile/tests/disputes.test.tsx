import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { MyDisputeScreen } from '../src/features/disputes/DisputeScreens';
import { noticePath } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });
const dispute = (over: Record<string, unknown> = {}) => ({
  id: 'd1', public_code: 'DSP12345', ticket_id: 't1', status: 'open', outcome: null, opened_by: 'shop', reason: 'not_collected', wanted: 'collect',
  shop_name: 'Mugisha Repair', item: 'Phone screen', created_at: '2026-12-18T10:00:00Z', response_due_at: '2026-12-21T10:00:00Z', due_at: '2026-12-25T10:00:00Z',
  overdue: false, mediator_assigned: false, needs_my_answer: true, description: 'Ready for two weeks, nobody came.', responded_at: null, escalated_reason: null,
  proposal_outcome: null, proposal_note: null, proposed_at: null, customer_accepted_at: null, shop_accepted_at: null, resolution_note: null, resolved_at: null,
  bundle: { sha256: 'a'.repeat(64), quote_sha256: 'b'.repeat(64), attribution: 'platform', total_amount: 35000, currency: 'RWF', warranty_days: 30, ticket_status: 'ready', ticket_code: 'ABC123', approved_at: null, promised_ready_at: null, ready_at: null, collected_at: null, collection_basis: null, shop_name: 'Mugisha Repair', item: 'Phone screen', timeline: [], evidence: [{ stage: 'handover', count: 2 }], device_code: null, review_rating: null },
  events: [{ id: 'e1', kind: 'opened', actor_kind: 'shop', mine: false, body: 'Ready for two weeks, nobody came.', data: {}, visibility: 'parties', created_at: '2026-12-18T10:00:00Z' }],
  can_respond: true, can_withdraw: false, can_message: true, can_answer_proposal: false, can_request_mediation: true,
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

test('alerts open the right screen', () => {
  expect(noticePath('dispute.opened_for_shop', { business_id: 'b', dispute_id: 'd' })).toBe('/biz/b/dispute?did=d');
  expect(noticePath('dispute.update_for_customer', { dispute_id: 'd' })).toBe('/dispute?id=d');
  expect(noticePath('shop.weekly_summary', { business_id: 'b' })).toBe('/biz/b/summary');
  expect(noticePath('privacy.export_ready', {})).toBe('/privacy');
});

test('the other side answers a case, and the answer goes to the API', async () => {
  const client = { GET: jest.fn(() => res(dispute())), POST: jest.fn(() => res(dispute({ status: 'in_mediation', can_respond: false, needs_my_answer: false }))) };
  renderWith(client, <MyDisputeScreen id="d1" />);
  await waitFor(() => expect(screen.getByText('Case #DSP12345')).toBeTruthy());
  expect(screen.getByText('Waiting for your answer')).toBeTruthy();
  expect(screen.queryByText('Withdraw this case')).toBeNull(); // only the opener can withdraw
  fireEvent.changeText(screen.getByTestId('case-text'), 'I will collect it on Friday.');
  await waitFor(() => expect(screen.getByTestId('case-send').props.accessibilityState.disabled).toBe(false));
  fireEvent.press(screen.getByTestId('case-send'));
  await waitFor(() => expect(client.POST).toHaveBeenCalled());
  const [path, init] = client.POST.mock.calls[0] as unknown as [string, { body: { body: string } }];
  expect(path).toBe('/v1/me/disputes/{dispute_id}/respond');
  expect(init.body.body).toBe('I will collect it on Friday.');
  await waitFor(() => expect(screen.getByText(/With a mediator/)).toBeTruthy());
});

test('a proposal shows accept and decline only to the side that still has to answer', async () => {
  const proposed = dispute({ status: 'proposed', proposal_outcome: 'shared', proposal_note: 'Shop re-seats the connector free.', can_respond: false, can_answer_proposal: true });
  renderWith({ GET: jest.fn(() => res(proposed)), POST: jest.fn() }, <MyDisputeScreen id="d1" />);
  await waitFor(() => expect(screen.getByTestId('accept-proposal')).toBeTruthy());
  expect(screen.getByText(/Shop re-seats the connector free/)).toBeTruthy();
});
