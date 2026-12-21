import { NetworkError, type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { AuthProvider } from '../src/auth/auth-provider';
import { ThreadScreen } from '../src/features/conversations/ThreadScreen';
import { I18nProvider } from '../src/lib/i18n';

const mockEnqueue = jest.fn(async () => undefined);
let mockItems: unknown[] = [];
jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));
jest.mock('../src/features/shop/PhotoStrip', () => ({ PhotoStrip: () => null }));
jest.mock('../src/lib/outbox-provider', () => ({
  useOutbox: () => ({ ready: true, items: mockItems, waiting: mockItems.length, enqueue: mockEnqueue, retry: jest.fn(), discard: jest.fn(), flush: jest.fn() }),
}));

const res = (data: unknown, status = 200) => Promise.resolve({ data, response: new Response(null, { status }) });
const conversation = {
  id: 'c1', code: 'ABC', request_id: 'r1', business_id: 'b1', item: 'Phone repair', district_name: 'Musanze', title: 'Keza Phones',
  last_message: null, last_sender: null, last_message_at: null, unread: 0, needs_reply: false, can_write: true, closed_reason: null,
  blocked_by_me: false, ticket_id: null,
};

function renderThread(client: unknown) {
  const auth = { getState: () => ({ status: 'authenticated', user: null, offline: false }), subscribe: () => () => undefined, restore: jest.fn(), client } as unknown as AuthManager;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, refetchInterval: false } } });
  return render(
    <I18nProvider initial="en">
      <QueryClientProvider client={qc}><AuthProvider manager={auth}><ThreadScreen side={{}} conversationId="c1" /></AuthProvider></QueryClientProvider>
    </I18nProvider>,
  );
}

test('a message sent with no connection is saved on the phone with its own key', async () => {
  const client = {
    GET: jest.fn((p: string) => (p.endsWith('/quick-replies') ? res({ built_in: [], saved: [] }) : p.endsWith('/messages') ? res({ items: [], next_cursor: null }) : res(conversation))),
    POST: jest.fn((p: string) => (p.endsWith('/read') ? res(undefined, 204) : Promise.reject(new NetworkError(new Error('offline'))))),
  };
  await renderThread(client);
  await fireEvent.changeText(await screen.findByLabelText('Message'), 'I will come at 5');
  await fireEvent.press(screen.getByTestId('send-message'));
  await waitFor(() => expect(mockEnqueue).toHaveBeenCalledTimes(1));
  const [kind, payload, key] = mockEnqueue.mock.calls[0] as unknown as [string, { conversationId: string; message: { body: string; key: string } }, string];
  expect(kind).toBe('chat.send');
  expect(payload.conversationId).toBe('c1');
  expect(payload.message.body).toBe('I will come at 5');
  expect(key).toBe(payload.message.key); // replay can never post it twice
});

test('a queued message shows as waiting in the thread', async () => {
  mockItems = [{ id: 'o1', kind: 'chat.send', status: 'pending', attempts: 0, payload: { conversationId: 'c1', message: { body: 'On my way', key: 'k', photoIds: [] } } }];
  const client = {
    GET: jest.fn((p: string) => (p.endsWith('/quick-replies') ? res({ built_in: [], saved: [] }) : p.endsWith('/messages') ? res({ items: [], next_cursor: null }) : res(conversation))),
    POST: jest.fn(() => res(undefined, 204)),
  };
  await renderThread(client);
  expect(await screen.findByTestId('queued-o1')).toBeTruthy();
  expect(screen.getByText('On my way')).toBeTruthy();
  mockItems = [];
});
