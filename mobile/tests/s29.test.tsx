import { ApiError, type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { FeedScreen } from '../src/features/social/FeedScreen';
import { OffersScreen } from '../src/features/social/OffersScreen';
import { ShopPostsScreen } from '../src/features/social/ShopPostsScreen';
import { friendlyError } from '../src/lib/call';
import { flagsOf } from '../src/lib/client-config';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

async function mount(ui: ReactElement, routes: Record<string, unknown>) {
  const PUT = jest.fn((_path: string, _init?: unknown) => res(routes['PUT']));
  const client = { GET: jest.fn((path: string) => res(routes[path] ?? [])), PUT, POST: jest.fn(), DELETE: jest.fn() };
  const state = () => ({ status: 'authenticated', user: { roles: [] } });
  const auth = { client, getAccessToken: async () => 'x', subscribe: () => () => undefined, getState: state, restore: async () => undefined } as unknown as AuthManager;
  await render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <I18nProvider>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { PUT };
}

const consent = {
  version: 1, lang: 'en', text: 'I agree to offers.', night_text: 'Also at night.', history: [], phone_available: true, offers_enabled: false,
  channels: [{ channel: 'whatsapp', granted: false, night_allowed: false }, { channel: 'sms', granted: false, night_allowed: false }],
};

it('keeps the feed hidden unless the server switches it on', () => {
  expect(flagsOf(null).feed).toBe(false);
  expect(flagsOf({ min_supported_version: {}, flags: { feed: true } }).feed).toBe(true);
});

it('explains a social problem in words', () => {
  const err = new ApiError(409, 'social.verification_required', { code: 'social.verification_required' });
  expect(friendlyError(err).key).toBe('problems.social.verification_required');
});

it('shows a followed shop’s post', async () => {
  const shop = { id: 's', name: 'Duka', slug: 'duka', verification_tier: 'verified' };
  const post = { id: 'p', kind: 'offer', body: 'Half price screens today', photos: [], shop };
  await mount(<FeedScreen />, { '/v1/me/feed': { following: 1, next_cursor: null, items: [{ type: 'post', id: 'p', published_at: '2027-01-01T08:00:00Z', post, shop, photos: [] }] } });
  expect(await screen.findByText('Half price screens today')).toBeTruthy();
});

it('sends only the consent the person switched on', async () => {
  const { PUT } = await mount(<OffersScreen />, { '/v1/me/marketing-consent': consent, PUT: consent });
  await fireEvent(await screen.findByLabelText('SMS'), 'valueChange', true);
  await fireEvent.press(screen.getByTestId('offers-save'));
  await waitFor(() => expect(PUT.mock.calls[0]?.[1]).toEqual({ body: { channels: ['sms'], night_allowed: false, version: 1, lang: 'en' } }));
});

it('tells an unverified shop why it cannot post', async () => {
  await mount(<ShopPostsScreen businessId="b" />, {
    '/v1/businesses/{business_id}': { my_role: 'owner' },
    '/v1/businesses/{business_id}/posts': { items: [], followers: 0, can_post: false, next_cursor: null },
  });
  expect(await screen.findByText(/Only verified shops can post/)).toBeTruthy();
});
