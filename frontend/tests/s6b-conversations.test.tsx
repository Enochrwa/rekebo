import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ReportsQueue } from '@/features/admin/reports';
import { looksLikePhone } from '@/features/conversations/api';
import { CustomerChat, useOpenChat } from '@/features/conversations/customer-chat';
import { ShopMessages } from '@/features/conversations/inbox';
import { Thread } from '@/features/conversations/thread';
import { noticeHref } from '@/features/notifications/notices';
import { apiError, fakeManager, ok, renderWith } from './helpers';

const pub = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn(), PUT: vi.fn(), DELETE: vi.fn() }));
vi.mock('@/lib/public-client', () => ({ publicClient: () => pub, apiLang: () => 'en' }));
vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }), usePathname: () => '/', useParams: () => ({}) }));

const signedIn = { status: 'authenticated' as const };
const conversation = {
  id: 'c1', code: 'ABCDEFGHJKMN', request_id: 'r1', business_id: 'b1', item: 'Phone repair', district_name: 'Musanze',
  title: 'Keza Phones', last_message: 'Is it ready?', last_sender: 'customer', last_message_at: '2026-12-17T08:00:00Z',
  unread: 2, needs_reply: true, can_write: true, closed_reason: null, blocked_by_me: false, ticket_id: null,
};
const message = (seq: number, over: Record<string, unknown> = {}) => ({
  id: `m${seq}`, seq, sender: 'shop', mine: false, body: `message ${seq}`, quick_reply: null, via: 'app', photos: [], hidden: false, removed: false,
  created_at: '2026-12-17T08:00:00Z', ...over,
});
const replies = { built_in: [{ key: 'on_my_way', text: 'I am on my way' }], saved: [] };

function get(head: Record<string, unknown> = {}, items = [message(2), message(1, { mine: true, sender: 'customer', via: 'whatsapp' })]) {
  return async (path: string) => {
    if (path.endsWith('/quick-replies')) return ok(replies);
    if (path.endsWith('/messages')) return ok({ items, next_cursor: null });
    if (path.endsWith('/unread')) return ok({ unread: 0, threads: 0 });
    return ok({ ...conversation, ...head });
  };
}

beforeEach(() => vi.clearAllMocks());

describe('thread', () => {
  it('reads oldest first, marks read once and names the channel', async () => {
    const m = fakeManager({}, signedIn);
    m.client.GET.mockImplementation(get());
    m.client.POST.mockResolvedValue(ok(undefined, 204));
    renderWith(<Thread side={{ kind: 'customer' }} conversationId="c1" />, m);
    const bubbles = await screen.findAllByTestId('message');
    expect(bubbles.map((b) => within(b).getByText(/^message \d/).textContent)).toEqual(['message 1', 'message 2']);
    expect(screen.getByText('via WhatsApp')).toBeInTheDocument();
    await waitFor(() => expect(m.client.POST).toHaveBeenCalledWith('/v1/conversations/{conversation_id}/read', expect.objectContaining({ body: { seq: 2 } })));
  });

  it('sends a quick reply, and retries a failed draft with the same key', async () => {
    const m = fakeManager({}, signedIn);
    m.client.GET.mockImplementation(get({}, []));
    let fail = true;
    m.client.POST.mockImplementation(async () => {
      if (fail) {
        fail = false;
        throw apiError('conversation.slow_down', 429);
      }
      return ok(message(1, { mine: true }), 201);
    });
    renderWith(<Thread side={{ kind: 'customer' }} conversationId="c1" />, m);
    await userEvent.type(await screen.findByPlaceholderText('Write a message'), 'Hello');
    await userEvent.click(screen.getByRole('button', { name: 'Send' }));
    expect(await screen.findByText('You are sending too fast. Wait a minute.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    await waitFor(() => expect(m.client.POST).toHaveBeenCalledTimes(2));
    const keys = m.client.POST.mock.calls.map((c) => c[1].params.header['Idempotency-Key']);
    expect(keys[0]).toBe(keys[1]);
    await userEvent.click(await screen.findByRole('button', { name: 'I am on my way' }));
    await waitFor(() => expect(m.client.POST.mock.calls[2]![1].body).toEqual({ quick_reply: 'on_my_way', photo_media_ids: [] }));
  });

  it('warns about a phone number and explains a closed chat', async () => {
    const m = fakeManager({}, signedIn);
    m.client.GET.mockImplementation(get());
    m.client.POST.mockResolvedValue(ok(undefined, 204));
    const view = renderWith(<Thread side={{ kind: 'customer' }} conversationId="c1" />, m);
    await userEvent.type(await screen.findByPlaceholderText('Write a message'), 'call 0788 123 456');
    expect(screen.getByText(/looks like a phone number/)).toBeInTheDocument();
    view.unmount();
    m.client.GET.mockImplementation(get({ can_write: false, closed_reason: 'not_chosen' }));
    renderWith(<Thread side={{ kind: 'customer' }} conversationId="c1" />, m);
    expect(await screen.findByText(/chose another quote/)).toBeInTheDocument();
    expect(screen.queryByPlaceholderText('Write a message')).not.toBeInTheDocument();
  });

  it('blocks after a confirmation and reports a message', async () => {
    const m = fakeManager({}, signedIn);
    m.client.GET.mockImplementation(get());
    m.client.POST.mockResolvedValue(ok(undefined, 204));
    m.client.PUT.mockResolvedValue(ok(undefined, 204));
    renderWith(<Thread side={{ kind: 'customer' }} conversationId="c1" />, m);
    await userEvent.click(await screen.findByRole('button', { name: 'Report' }));
    await userEvent.click(screen.getByRole('button', { name: 'Send report' }));
    expect(await screen.findByText(/Rekebo will look at it/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Block' }));
    expect(m.client.PUT).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Block' }));
    await waitFor(() => expect(m.client.PUT).toHaveBeenCalled());
  });
});

function Opener() {
  const open = useOpenChat();
  return <button type="button" onClick={() => open?.('b1')}>ask</button>;
}

describe('tracking link chat', () => {
  it('asks for a phone code before opening anything', async () => {
    renderWith(<CustomerChat requestId="r1" linkOnly><Opener /></CustomerChat>, fakeManager());
    await userEvent.click(screen.getByRole('button', { name: 'ask' }));
    expect(screen.getByRole('dialog', { name: 'Confirm your phone to chat' })).toBeInTheDocument();
    expect(pub.POST).not.toHaveBeenCalled();
    expect(pub.GET).not.toHaveBeenCalled();
  });
});

describe('inbox, links and moderation', () => {
  it('lists shop threads and filters those needing a reply', async () => {
    const m = fakeManager({}, signedIn);
    m.client.GET.mockResolvedValue(ok({ items: [conversation], next_cursor: null, unread_total: 2 }));
    renderWith(<ShopMessages businessId="b1" />, m);
    expect(await screen.findByRole('link', { name: /Keza Phones/ })).toHaveAttribute('href', '/shop/b1/messages/c1');
    await userEvent.click(screen.getByRole('button', { name: 'Needs a reply' }));
    await waitFor(() => expect(m.client.GET).toHaveBeenLastCalledWith('/v1/businesses/{business_id}/conversations', expect.objectContaining({ params: expect.objectContaining({ query: { lang: 'en', needs_reply: true } }) })));
  });

  it('routes message notices to the right side', () => {
    expect(noticeHref({ kind: 'message.new', params: { conversation_id: 'c1', business_id: 'b1' } })).toBe('/shop/b1/messages/c1');
    expect(noticeHref({ kind: 'message.new', params: { conversation_id: 'c1', request_id: 'r1' } })).toBe('/me/messages/c1');
  });

  it('spots Rwandan numbers only', () => {
    for (const yes of ['+250 788 123 456', '0788123456', 'call 072-812-3456']) expect(looksLikePhone(yes)).toBe(true);
    for (const no of ['45000 RWF', 'ready at 14:00 on 2026-12-18']) expect(looksLikePhone(no)).toBe(false);
  });

  it('opens a reported thread only on request and hides the message', async () => {
    const m = fakeManager({}, signedIn);
    m.client.GET.mockImplementation(async (path: string) =>
      path === '/v1/admin/reports'
        ? ok({ items: [], next_cursor: null, open_count: 0 })
        : path.endsWith('/conversation')
        ? ok({ conversation_id: 'c1', business_id: 'b1', shop_name: 'Keza Phones', messages: [{ id: 'm1', seq: 1, sender: 'shop', body: 'rude words', photos: [], hidden: false, reported: true, created_at: '2026-12-17T08:00:00Z' }] })
        : ok({ items: [{ id: 'p1', message_id: 'm1', reason: 'abuse', note: null, status: 'open', created_at: '2026-12-17T08:00:00Z' }], next_cursor: null, open_count: 1 }),
    );
    m.client.POST.mockResolvedValue(ok({}));
    renderWith(<ReportsQueue />, m);
    await userEvent.click(await screen.findByRole('button', { name: 'View conversation' }));
    expect(await screen.findByText('rude words')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Hide message' }));
    await waitFor(() => expect(m.client.POST).toHaveBeenCalledWith('/v1/admin/message-reports/{report_id}/resolve', expect.objectContaining({ body: { action: 'hide_message' } })));
  });
});
