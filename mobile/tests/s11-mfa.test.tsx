import type { AuthManager } from '@rekebo/api-client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { AuthProvider } from '../src/auth/auth-provider';
import { MfaGate, SecuritySection } from '../src/features/security/Mfa';
import { I18nProvider } from '../src/lib/i18n';
import { friendlyErrors } from '../src/lib/call';
import { ApiError } from '@rekebo/api-client';
import { Text } from 'react-native';

jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'en' }] }));
jest.mock('expo-secure-store', () => ({}));
jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn(), back: jest.fn() }) }));

const res = (status = 200) => new Response(null, { status });
const ok = (data: unknown) => ({ data, response: res() });
const fail = (code: string, status: number) => ({ error: { code, status }, response: res(status) });
const status = (over: Record<string, unknown> = {}) => ({ enrolled: true, required: true, verified: false, recovery_codes_left: 10, locked_until: null, ...over });

type H = (path: string, init?: { body?: unknown }) => unknown;
function makeAuth(roles: string[], handlers: { GET?: H; POST?: H; DELETE?: H }) {
  const wrap = (h?: H) => jest.fn(async (p: string, i?: { body?: unknown }) => (h ? h(p, i) : ok({})));
  const client = { GET: wrap(handlers.GET), POST: wrap(handlers.POST), DELETE: wrap(handlers.DELETE), PUT: wrap(), PATCH: wrap() };
  const state = { status: 'authenticated', user: { id: 'u', roles }, offline: false };
  return { getState: () => state, subscribe: () => () => undefined, restore: jest.fn(), client } as unknown as AuthManager & { client: typeof client };
}
const clients: QueryClient[] = [];
afterEach(() => clients.splice(0).forEach((c) => c.clear()));
function renderWith(auth: AuthManager, ui: ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  clients.push(qc);
  return render(<I18nProvider initial="en"><QueryClientProvider client={qc}><AuthProvider manager={auth}>{ui}</AuthProvider></QueryClientProvider></I18nProvider>);
}

describe('second step on the phone (S11-02)', () => {
  it('holds agent screens closed until the phone verifies, then opens them', async () => {
    let verified = false;
    const auth = makeAuth(['agent'], {
      GET: () => ok(status({ verified })),
      POST: (_p, i) => { verified = true; return ok({ status: status({ verified: true }), recovery_codes_left: null, body: i }); },
    });
    await renderWith(auth, <MfaGate><Text>field tools</Text></MfaGate>);
    expect(await screen.findByTestId('mfa-gate')).toBeTruthy();
    expect(screen.queryByText('field tools')).toBeNull();
    await fireEvent.changeText(screen.getByTestId('mfa-code'), '123456');
    await fireEvent.press(screen.getByTestId('mfa-verify'));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/me/mfa/verify', { body: { code: '123456' } }));
    expect(await screen.findByText('field tools')).toBeTruthy();
  });

  it('accepts a recovery code instead', async () => {
    const auth = makeAuth(['agent'], { GET: () => ok(status()), POST: () => fail('mfa.code_invalid', 401) });
    await renderWith(auth, <MfaGate><Text>field tools</Text></MfaGate>);
    await fireEvent.press(await screen.findByTestId('mfa-toggle-recovery'));
    await fireEvent.changeText(screen.getByTestId('mfa-code'), 'abcde-fghjk');
    await fireEvent.press(screen.getByTestId('mfa-verify'));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/me/mfa/verify', { body: { recovery_code: 'abcde-fghjk' } }));
  });

  it('never asks ordinary people for anything', async () => {
    const auth = makeAuth([], {});
    await renderWith(auth, <MfaGate><Text>plain</Text></MfaGate>);
    expect(await screen.findByText('plain')).toBeTruthy();
    expect(auth.client.GET).not.toHaveBeenCalled();
  });

  it('sets up an authenticator: key shown, code confirmed, recovery codes shown once', async () => {
    const auth = makeAuth(['agent'], {
      GET: () => ok(status({ enrolled: false })),
      POST: (p) => (p.endsWith('/enrol') ? ok({ secret: 'JBSWY3DPEHPK3PXP', otpauth_uri: 'otpauth://totp/Rekebo:x?secret=JBSWY3DPEHPK3PXP' })
        : ok({ recovery_codes: ['aaaaa-bbbbb'], status: status({ verified: true }) })),
    });
    await renderWith(auth, <MfaGate><Text>field tools</Text></MfaGate>);
    await fireEvent.press(await screen.findByTestId('mfa-start'));
    expect((await screen.findByTestId('mfa-secret')).props.children).toBe('JBSW Y3DP EHPK 3PXP');
    expect(screen.getByTestId('qr-code')).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('mfa-code'), '654321');
    await fireEvent.press(screen.getByTestId('mfa-confirm'));
    expect(await screen.findByText('aaaaa-bbbbb')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('recovery-saved'));
    await fireEvent.press(screen.getByTestId('recovery-done'));
  });

  it('lets an ordinary user turn it off, but not staff', async () => {
    const plain = makeAuth([], { GET: () => ok(status({ required: false, verified: true })) });
    const first = await renderWith(plain, <SecuritySection />);
    expect(await screen.findByTestId('security-disable')).toBeTruthy();
    first.unmount();
    const staff = makeAuth(['agent'], { GET: () => ok(status({ verified: true })) });
    await renderWith(staff, <SecuritySection />);
    expect(await screen.findByText('Staff accounts cannot turn this off.')).toBeTruthy();
    expect(screen.queryByTestId('security-disable')).toBeNull();
  });

  it('explains wrong codes in plain words', () => {
    const e = new ApiError(401, 'mfa.code_invalid');
    expect(friendlyErrors(e)[0]!.key).toBe('problems.mfa.code_invalid');
  });
});
