import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { MfaGate, SecurityPanel } from '@/features/auth/mfa';
import { apiError, fakeManager, ok, renderWith } from './helpers';

const staffState = { status: 'authenticated' as const, user: { id: 'u', roles: ['admin'] } as never };
const status = (over: Record<string, unknown> = {}) => ({ enrolled: true, required: true, verified: false, recovery_codes_left: 10, locked_until: null, ...over });

describe('MfaGate', () => {
  it('keeps staff tools closed until the device verifies, then opens them', async () => {
    const auth = fakeManager({}, staffState);
    auth.client.GET.mockResolvedValueOnce(ok(status())).mockResolvedValue(ok(status({ verified: true })));
    auth.client.POST.mockResolvedValue(ok(status({ verified: true }) && { status: status({ verified: true }), recovery_codes_left: null }));
    renderWith(<MfaGate><p>secret tools</p></MfaGate>, auth);

    expect(await screen.findByText(/6-digit code from your authenticator/i)).toBeInTheDocument();
    expect(screen.queryByText('secret tools')).toBeNull();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('6-digit code'), '123 456');
    await user.click(screen.getByRole('button', { name: 'Verify' }));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/me/mfa/verify', { body: { code: '123456' } }));
    expect(await screen.findByText('secret tools')).toBeInTheDocument();
  });

  it('sends a recovery code when asked to, and shows a friendly error for a wrong code', async () => {
    const auth = fakeManager({}, staffState);
    auth.client.GET.mockResolvedValue(ok(status()));
    auth.client.POST.mockRejectedValue(apiError('mfa.code_invalid', 401));
    renderWith(<MfaGate><p>secret tools</p></MfaGate>, auth);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Use a recovery code instead' }));
    await user.type(screen.getByLabelText('Recovery code'), 'abcde-fghjk');
    await user.click(screen.getByRole('button', { name: 'Verify' }));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/me/mfa/verify', { body: { recovery_code: 'abcde-fghjk' } }));
    expect(await screen.findByText(/That code is not right/)).toBeInTheDocument();
  });

  it('walks a new staff member through setup and shows recovery codes once', async () => {
    const auth = fakeManager({}, staffState);
    auth.client.GET.mockResolvedValue(ok(status({ enrolled: false })));
    auth.client.POST.mockImplementation(async (path: string) =>
      path.endsWith('/enrol') ? ok({ secret: 'JBSWY3DPEHPK3PXP', otpauth_uri: 'otpauth://totp/Rekebo:x?secret=JBSWY3DPEHPK3PXP' })
        : ok({ recovery_codes: ['aaaaa-bbbbb', 'ccccc-ddddd'], status: status({ verified: true }) }));
    renderWith(<MfaGate><p>secret tools</p></MfaGate>, auth);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Set up authenticator' }));
    expect(await screen.findByTestId('mfa-secret')).toHaveTextContent('JBSW Y3DP EHPK 3PXP');
    await user.type(screen.getByLabelText('6-digit code'), '654321');
    await user.click(screen.getByRole('button', { name: 'Turn on' }));
    expect(await screen.findByText('aaaaa-bbbbb')).toBeInTheDocument();
    const done = screen.getByRole('button', { name: 'Done' });
    expect(done).toBeDisabled();
    await user.click(screen.getByLabelText('I have saved these codes'));
    expect(done).toBeEnabled();
  });

  it('does not touch people without a staff role', async () => {
    const auth = fakeManager({}, { status: 'authenticated', user: { id: 'u', roles: [] } as never });
    renderWith(<MfaGate><p>plain page</p></MfaGate>, auth);
    expect(await screen.findByText('plain page')).toBeInTheDocument();
    expect(auth.client.GET).not.toHaveBeenCalled();
  });
});

describe('SecurityPanel', () => {
  it('lets an ordinary user turn the second step off but not a staff member', async () => {
    const plain = fakeManager({}, { status: 'authenticated', user: { id: 'u', roles: [] } as never });
    plain.client.GET.mockResolvedValue(ok(status({ required: false, verified: true })));
    const { unmount } = renderWith(<SecurityPanel />, plain);
    expect(await screen.findByRole('button', { name: 'Turn off' })).toBeInTheDocument();
    unmount();

    const staff = fakeManager({}, staffState);
    staff.client.GET.mockResolvedValue(ok(status({ verified: true })));
    renderWith(<SecurityPanel />, staff);
    expect(await screen.findByText('Staff accounts cannot turn this off.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Turn off' })).toBeNull();
  });
});
