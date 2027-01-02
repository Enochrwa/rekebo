import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { AuthProvider } from '../src/auth/auth-provider';
import { HomeNow } from '../src/features/home/HomeNow';
import { I18nProvider } from '../src/lib/i18n';

const mockPush = jest.fn();
jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: mockPush }), useFocusEffect: () => undefined }));

const res = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

function renderHome(summary: unknown) {
  const client = { GET: jest.fn(() => res(summary)) };
  const auth = { getState: () => ({ status: 'authenticated', user: null, offline: false }), subscribe: () => () => undefined, restore: jest.fn(), client } as unknown as AuthManager;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  return render(
    <I18nProvider initial="en">
      <QueryClientProvider client={qc}><AuthProvider manager={auth}><HomeNow /></AuthProvider></QueryClientProvider>
    </I18nProvider>,
  );
}

test('a ready repair and waiting quotes each offer their next step', async () => {
  await renderHome({
    repair: { ticket_id: 't1', request_id: 'r1', item: 'Smartphones', shop: { id: 'b1', name: 'Mugisha Repair', slug: 'm' }, status: 'ready', step: 6, steps: 7, promised_ready_at: '2027-01-05T00:00:00Z', overdue: false },
    repairs_active: 1,
    request: { request_id: 'r2', item: 'Laptops', quote_count: 2, created_at: '2027-01-01T00:00:00Z' },
    requests_waiting: 1,
  });
  expect(await screen.findByText('Ready. Collect it from Mugisha Repair.')).toBeTruthy();
  expect(screen.getByText('Compare quotes (2)')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('home-follow'));
  expect(mockPush).toHaveBeenCalledWith('/requests/r1');
});

test('with nothing pending only the shortcuts show', async () => {
  await renderHome({ repair: null, repairs_active: 0, request: null, requests_waiting: 0 });
  expect(await screen.findByLabelText('My devices')).toBeTruthy();
  expect(screen.queryByTestId('home-repair')).toBeNull();
});
