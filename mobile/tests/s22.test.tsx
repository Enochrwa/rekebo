import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import type { Inspection } from '../src/features/cheki/common';
import { BookScreen } from '../src/features/cheki/Customer';
import { InspectorView } from '../src/features/cheki/Inspector';
import { noticePath } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';
import { safePath } from '../src/lib/push/paths';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

async function mount(ui: ReactElement, answer: unknown = {}) {
  const client = { GET: jest.fn(() => res([])), POST: jest.fn((_path: string, _init?: unknown) => res(answer)), PUT: jest.fn((_path: string, _init?: unknown) => res({})), DELETE: jest.fn() };
  const state = () => ({ status: 'authenticated', user: { roles: [] } });
  const auth = { client, getAccessToken: async () => 'x', subscribe: () => () => undefined, getState: state, restore: async () => undefined } as unknown as AuthManager;
  await render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { gcTime: 0 } } })}>
      <I18nProvider>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
  return client;
}

const job = {
  id: 'i1', status: 'accepted', role: 'inspector', fee: 5000, platform_fee: 1000, note: '', report: null,
  contact: null, shop: null, identifiers: null,
  checklist: [{ key: 'powers_on', label: 'Turns on', critical: true }, { key: 'screen', label: 'Screen', critical: false }],
} as unknown as Inspection;

it('sends a report only when every item is answered and the payment is referenced', async () => {
  const client = await mount(<InspectorView job={job} />);
  await fireEvent.press(screen.getByTestId('powers_on-pass'));
  await fireEvent.press(screen.getByTestId('cheki-submit'));
  expect(client.POST).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByTestId('screen-fail'));
  await fireEvent.changeText(screen.getByTestId('cheki-ref'), 'TX-1');
  await fireEvent.press(screen.getByTestId('cheki-submit'));
  await waitFor(() => expect(client.POST).toHaveBeenCalled());
  expect(client.POST.mock.calls[0]![1]).toMatchObject({ body: { answers: { powers_on: 'pass', screen: 'fail' }, identity_match: false, payment_ref: 'TX-1' } });
});

it('does not send a booking without consent', async () => {
  const client = await mount(<BookScreen listingId="l1" />);
  await fireEvent.changeText(screen.getByTestId('cheki-phone'), '0788000111');
  await fireEvent.press(screen.getByTestId('cheki-send'));
  expect(client.POST).not.toHaveBeenCalled();
});

it('opens Cheki notices and pushes in the right place', () => {
  const params = { inspection_id: 'i1' };
  expect(noticePath('cheki.report_ready', params)).toBe('/cheki/i1');
  expect(noticePath('cheki.inspector_job', params)).toBe('/cheki/inspector');
  for (const path of ['/cheki', '/cheki/i1', '/cheki/inspector']) expect(safePath(path)).toBe(path);
});
