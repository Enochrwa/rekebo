import { type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { ShopRequestScreen } from '../src/features/requests/ShopScreens';
import { emptyDraft, isComplete, noticePath, toBody } from '../src/features/requests/model';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));

const request = {
  id: 'r1', request_status: 'matched', my_status: 'viewed', category_name: 'Smartphones', fault_code: 'screen_broken',
  district_name: 'Gasabo', urgency: 'today', description: 'Cracked screen', photo_count: 0, photos: [],
  distance_m: 500, created_at: '2027-01-01T00:00:00Z', share_phone: true, customer_phone: null, decline_reason: null,
};
const ok = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

function renderWith(client: unknown, ui: ReactElement) {
  const auth = {
    getState: () => ({ status: 'authenticated', user: null, offline: false }),
    subscribe: () => () => undefined,
    restore: jest.fn(),
    client,
  } as unknown as AuthManager;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { gcTime: Infinity } } });
  return render(
    <I18nProvider initial="en">
      <QueryClientProvider client={qc}>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </QueryClientProvider>
    </I18nProvider>,
  );
}

test('the customer number appears only after the shop says it can help', async () => {
  const client = {
    GET: jest.fn(() => ok(request)),
    POST: jest.fn(() => ok({ ...request, my_status: 'interested', customer_phone: '+250788000000' })),
  };
  await renderWith(client, <ShopRequestScreen businessId="b1" requestId="r1" />);
  expect(await screen.findByText('Cracked screen')).toBeTruthy();
  expect(screen.queryByText('+250788000000')).toBeNull();
  await fireEvent.press(screen.getByTestId('interested'));
  await waitFor(() => expect(screen.getByText('+250788000000')).toBeTruthy());
  expect(client.POST).toHaveBeenCalledWith(
    '/v1/businesses/{business_id}/requests/{request_id}/respond',
    expect.objectContaining({ body: { action: 'interested', reason: null } }),
  );
});

test('drafts opt nobody in by default and need accepted terms', () => {
  const draft = { ...emptyDraft, categoryId: 'c', districtId: 'd', description: 'cracked screen here' };
  expect(isComplete(draft)).toBe(false);
  expect(isComplete({ ...draft, acceptTerms: true })).toBe(true);
  expect(toBody(draft, [])).toMatchObject({ notify_channels: [], share_phone: false });
  expect(noticePath('request.new', { business_id: 'b', request_id: 'r' })).toBe('/biz/b/requests/r');
});
