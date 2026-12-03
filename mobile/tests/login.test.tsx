import { ApiError, type AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { LoginFlow } from '../src/auth/LoginFlow';
import { AuthProvider } from '../src/auth/auth-provider';
import { I18nProvider } from '../src/lib/i18n';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));

const purposes = [
  { purpose: 'terms', version: 3, required: true, effective_from: '2026-12-01T00:00:00Z' },
  { purpose: 'privacy', version: 2, required: true, effective_from: '2026-12-01T00:00:00Z' },
  { purpose: 'marketing', version: 1, required: false, effective_from: '2026-12-01T00:00:00Z' },
];
const err = (code: string, status: number, body: Record<string, unknown> = {}, ra?: number) =>
  new ApiError(status, code, { code, ...body }, ra);

function fake(overrides: Record<string, unknown> = {}) {
  const state = { status: 'anonymous', user: null, offline: false };
  return {
    getState: () => state,
    subscribe: () => () => undefined,
    restore: jest.fn(async () => state),
    requestOtp: jest.fn(async () => ({ status: 'accepted', expires_in: 300, resend_after: 30 })),
    verifyOtp: jest.fn(async () => ({})),
    client: { GET: jest.fn(async () => ({ data: purposes, response: new Response(null, { status: 200 }) })) },
    ...overrides,
  } as unknown as AuthManager & { requestOtp: jest.Mock; verifyOtp: jest.Mock };
}

function renderFlow(auth: AuthManager, ui: ReactElement = <LoginFlow />) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  return render(
    <I18nProvider initial="en">
      <QueryClientProvider client={qc}>
        <AuthProvider manager={auth}>{ui}</AuthProvider>
      </QueryClientProvider>
    </I18nProvider>,
  );
}

test('invalid number is rejected locally', async () => {
  const auth = fake();
  await renderFlow(auth);
  await fireEvent.changeText(screen.getByLabelText('Phone number'), '123');
  await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
  expect(await screen.findByText('Enter a valid phone number.')).toBeTruthy();
  expect(auth.requestOtp).not.toHaveBeenCalled();
});

test('sends E.164 + channel, then signs in when the 6th digit is entered', async () => {
  const auth = fake();
  await renderFlow(auth);
  await fireEvent.press(screen.getByRole('radio', { name: 'SMS' }));
  await fireEvent.changeText(screen.getByLabelText('Phone number'), '0788 123 456');
  await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
  expect(auth.requestOtp).toHaveBeenCalledWith('+250788123456', 'sms');
  const input = await screen.findByLabelText('6-digit code');
  await fireEvent.changeText(input, '123456');
  await waitFor(() => expect(auth.verifyOtp).toHaveBeenCalledTimes(1));
  expect(auth.verifyOtp.mock.calls[0]![0]).toMatchObject({ phone: '+250788123456', code: '123456' });
  expect(auth.verifyOtp.mock.calls[0]![0]).not.toHaveProperty('consents');
});

test('wrong code shows attempts left', async () => {
  const auth = fake({ verifyOtp: jest.fn().mockRejectedValue(err('otp.invalid', 401, { attempts_remaining: 3 })) });
  await renderFlow(auth);
  await fireEvent.changeText(screen.getByLabelText('Phone number'), '0788123456');
  await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
  await fireEvent.changeText(await screen.findByLabelText('6-digit code'), '000000');
  expect(await screen.findByText('That code is not correct. Attempts left: 3.')).toBeTruthy();
});

test('new account: consent step sends current versions, nothing optional pre-selected', async () => {
  const verifyOtp = jest.fn().mockRejectedValueOnce(err('consent.required', 422)).mockResolvedValueOnce({});
  const auth = fake({ verifyOtp });
  await renderFlow(auth);
  await fireEvent.changeText(screen.getByLabelText('Phone number'), '0788123456');
  await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
  await fireEvent.changeText(await screen.findByLabelText('6-digit code'), '123456');

  expect(await screen.findByText('One last step')).toBeTruthy();
  const create = screen.getByRole('button', { name: 'Create my account' });
  expect(create.props.accessibilityState?.disabled ?? create.props['aria-disabled']).toBeTruthy();
  expect(screen.getByLabelText('Offers and news').props.value).toBe(false);

  await fireEvent(screen.getByLabelText('I accept the Terms of Service'), 'valueChange', true);
  await fireEvent(screen.getByLabelText('I have read the Privacy Notice'), 'valueChange', true);
  await fireEvent(screen.getByLabelText(/minimum age/), 'valueChange', true);
  await fireEvent(screen.getByLabelText('Offers and news'), 'valueChange', true);
  await waitFor(() => expect(screen.getByRole('button', { name: 'Create my account' }).props.accessibilityState?.disabled).toBeFalsy());
  await fireEvent.press(screen.getByRole('button', { name: 'Create my account' }));

  await waitFor(() => expect(verifyOtp).toHaveBeenCalledTimes(2));
  expect(verifyOtp.mock.calls[1]![0]).toMatchObject({
    ageConfirmed: true,
    consents: [
      { purpose: 'terms', version: 3, granted: true },
      { purpose: 'privacy', version: 2, granted: true },
      { purpose: 'marketing', version: 1, granted: true },
    ],
  });
});

test('too_soon still lets the user enter the code they already have', async () => {
  const auth = fake({ requestOtp: jest.fn().mockRejectedValue(err('otp.too_soon', 429, {}, 12)) });
  await renderFlow(auth);
  await fireEvent.changeText(screen.getByLabelText('Phone number'), '0788123456');
  await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
  expect(await screen.findByText('Enter your code')).toBeTruthy();
});
