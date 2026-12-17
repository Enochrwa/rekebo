import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { InboxScreen } from '../src/features/conversations/InboxScreen';
import { OpenChatButton } from '../src/features/conversations/OpenChatButton';
import { ThreadScreen } from '../src/features/conversations/ThreadScreen';
import { inOrder, looksLikePhone } from '../src/features/conversations/model';
import { noticePath } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';

const mockPush = jest.fn();
jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: mockPush }) }));
jest.mock('../src/features/shop/PhotoStrip', () => ({ PhotoStrip: () => null }));

const res = (data: unknown, status = 200) => Promise.resolve({ data, response: new Response(null, { status }) });
const problem = (code: string, status: number) =>
  Promise.resolve({ error: { code, status }, response: new Response(JSON.stringify({ code }), { status }) });

const conversation = (over: Record<string, unknown> = {}) => ({
  id: 'c1', code: 'ABCDEFGHJKMN', request_id: 'r1', business_id: 'b1', item: 'Phone repair', district_name: 'Musanze', title: 'Keza Phones',
  last_message: 'Is it ready?', last_sender: 'customer', last_message_at: '2026-12-17T08:00:00Z', unread: 2, needs_reply: true,
  can_write: true, closed_reason: null, blocked_by_me: false, ticket_id: null, ...over,
});
const message = (seq: number, over: Record<string, unknown> = {}) => ({
  id: `m${seq}`, seq, sender: 'shop', mine: false, body: `message ${seq}`, quick_reply: null, via: 'app', photos: [], hidden: false, removed: false,
  created_at: '2026-12-17T08:00:00Z', ...over,
});

const get = (head: Record<string, unknown> = {}) => (path: string) => {
  if (path.endsWith('/quick-replies')) return res({ built_in: [{ key: 'on_my_way', text: 'I am on my way' }], saved: [] });
  if (path.endsWith('/messages')) return res({ items: [message(2), message(1, { mine: true, via: 'sms' })], next_cursor: null });
  if (path === '/v1/conversations') return res({ items: [conversation()], next_cursor: null, unread_total: 2 });
  return res(conversation(head));
};

function renderWith(client: unknown, ui: ReactElement) {
  const auth = { getState: () => ({ status: 'authenticated', user: null, offline: false }), subscribe: () => () => undefined, restore: jest.fn(), client } as unknown as AuthManager;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity, refetchInterval: false }, mutations: { gcTime: Infinity } } });
  return render(
    <I18nProvider initial="en">
      <QueryClientProvider client={qc}><AuthProvider manager={auth}>{ui}</AuthProvider></QueryClientProvider>
    </I18nProvider>,
  );
}

test('ordering, phone detection and alert routing', () => {
  expect(inOrder([{ items: [message(2), message(1)] }, { items: [message(1)] }] as never).map((m) => m.seq)).toEqual([1, 2]);
  expect(looksLikePhone('0788 123 456')).toBe(true);
  expect(looksLikePhone('45000 RWF')).toBe(false);
  expect(noticePath('message.new', { conversation_id: 'c', business_id: 'b' })).toBe('/biz/b/messages/c');
  expect(noticePath('message.new', { conversation_id: 'c', request_id: 'r' })).toBe('/messages/c');
});

test('the inbox shows unread threads and opens one', async () => {
  await renderWith({ GET: jest.fn(get()) }, <InboxScreen side={{}} />);
  await fireEvent.press(await screen.findByTestId('conversation-c1'));
  expect(screen.getByText('2 unread')).toBeTruthy();
  expect(mockPush).toHaveBeenCalledWith('/messages/c1');
});

test('a thread marks read, sends a quick reply and retries with the same key', async () => {
  let attempts = 0;
  const client = {
    GET: jest.fn(get()),
    POST: jest.fn((path: string) => {
      if (path.endsWith('/read')) return res(undefined, 204);
      attempts += 1;
      return attempts === 1 ? problem('conversation.slow_down', 429) : res(message(3, { mine: true }), 201);
    }),
  };
  await renderWith(client, <ThreadScreen side={{}} conversationId="c1" />);
  await fireEvent.press(await screen.findByTestId('quick-on_my_way'));
  await fireEvent.press(await screen.findByTestId('retry-quick'));
  await waitFor(() => expect(attempts).toBe(2));
  const calls = client.POST.mock.calls as unknown as [string, { params: { header: Record<string, string> }; body: { seq?: number; quick_reply?: string } }][];
  const sends = calls.filter(([p]) => p.endsWith('/messages'));
  expect(sends[0]![1].params.header['Idempotency-Key']).toBe(sends[1]![1].params.header['Idempotency-Key']);
  expect(sends[1]![1].body.quick_reply).toBe('on_my_way');
  expect(calls.find(([p]) => p.endsWith('/read'))![1].body.seq).toBe(2);
});

test('a closed thread explains itself and offers no composer', async () => {
  const client = { GET: jest.fn(get({ can_write: false, closed_reason: 'declined' })), POST: jest.fn(() => res(undefined, 204)) };
  await renderWith(client, <ThreadScreen side={{}} conversationId="c1" />);
  expect(await screen.findByText(/declined this request/)).toBeTruthy();
  expect(screen.queryByTestId('send-message')).toBeNull();
});

test('asking a question opens the thread and goes there', async () => {
  const client = { POST: jest.fn(() => res(conversation())) };
  await renderWith(client, <OpenChatButton side={{}} requestId="r1" businessId="b1" title="Ask" testID="ask" />);
  await fireEvent.press(screen.getByTestId('ask'));
  await waitFor(() => expect(mockPush).toHaveBeenCalledWith('/messages/c1'));
});
