import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { LoginFlow } from '@/features/auth/login-flow';
import { apiError, fakeManager, ok, renderWith } from './helpers';

const purposes = [
  { purpose: 'terms', version: 3, required: true, effective_from: '2026-12-01T00:00:00Z' },
  { purpose: 'privacy', version: 2, required: true, effective_from: '2026-12-01T00:00:00Z' },
  { purpose: 'marketing', version: 1, required: false, effective_from: '2026-12-01T00:00:00Z' },
];

async function enterPhone(user: ReturnType<typeof userEvent.setup>, value = '0788 123 456') {
  await user.type(screen.getByLabelText('Phone number'), value);
  await user.click(screen.getByRole('button', { name: 'Send code' }));
}

describe('LoginFlow', () => {
  it('rejects an invalid number locally without calling the API', async () => {
    const auth = fakeManager();
    renderWith(<LoginFlow onSignedIn={vi.fn()} />, auth);
    const user = userEvent.setup();
    await enterPhone(user, '123');
    expect(await screen.findByText('Enter a valid phone number.')).toBeInTheDocument();
    expect(auth.requestOtp).not.toHaveBeenCalled();
  });

  it('sends the E.164 number and the chosen channel, then asks for the code', async () => {
    const auth = fakeManager();
    renderWith(<LoginFlow onSignedIn={vi.fn()} />, auth);
    const user = userEvent.setup();
    await user.click(screen.getByLabelText('SMS'));
    await enterPhone(user);
    expect(auth.requestOtp).toHaveBeenCalledWith('+250788123456', 'sms');
    expect(await screen.findByRole('heading', { name: 'Enter your code' })).toBeInTheDocument();
    expect(screen.getByText(/\+250788123456/)).toBeInTheDocument();
    // resend is locked by the server-provided cooldown
    expect(screen.getByRole('button', { name: /Send a new code in \d+s/ })).toBeDisabled();
  });

  it('signs a returning user in as soon as the sixth digit is typed', async () => {
    const auth = fakeManager();
    const done = vi.fn();
    renderWith(<LoginFlow onSignedIn={done} />, auth);
    const user = userEvent.setup();
    await enterPhone(user);
    await user.type(await screen.findByLabelText('6-digit code'), '123 456');
    await waitFor(() => expect(done).toHaveBeenCalledOnce());
    expect(auth.verifyOtp).toHaveBeenCalledWith({ phone: '+250788123456', code: '123456', deviceLabel: 'Web' });
  });

  it('shows remaining attempts for a wrong code', async () => {
    const auth = fakeManager({
      verifyOtp: vi.fn().mockRejectedValue(apiError('otp.invalid', 401, { attempts_remaining: 3 })),
    });
    renderWith(<LoginFlow onSignedIn={vi.fn()} />, auth);
    const user = userEvent.setup();
    await enterPhone(user);
    await user.type(await screen.findByLabelText('6-digit code'), '000000');
    expect(await screen.findByRole('alert')).toHaveTextContent('Attempts left: 3.');
  });

  it('goes to the code step when a code was requested moments ago (too_soon)', async () => {
    const auth = fakeManager({
      requestOtp: vi.fn().mockRejectedValue(apiError('otp.too_soon', 429, {}, 12)),
    });
    renderWith(<LoginFlow onSignedIn={vi.fn()} />, auth);
    await enterPhone(userEvent.setup());
    expect(await screen.findByRole('heading', { name: 'Enter your code' })).toBeInTheDocument();
  });

  it('collects consent for a new account, with no optional box pre-ticked', async () => {
    const verifyOtp = vi
      .fn()
      .mockRejectedValueOnce(apiError('consent.required', 422, { required: [] }))
      .mockResolvedValueOnce({});
    const auth = fakeManager({ verifyOtp });
    auth.client.GET.mockResolvedValue(ok(purposes));
    const done = vi.fn();
    renderWith(<LoginFlow onSignedIn={done} />, auth);
    const user = userEvent.setup();
    await enterPhone(user);
    await user.type(await screen.findByLabelText('6-digit code'), '123456');

    expect(await screen.findByRole('heading', { name: 'One last step' })).toBeInTheDocument();
    const create = screen.getByRole('button', { name: 'Create my account' });
    expect(create).toBeDisabled();
    for (const name of ['Marketing', 'Offers and news', 'Help us improve']) {
      const box = screen.queryByLabelText(new RegExp(name));
      if (box) expect(box).not.toBeChecked();
    }
    await user.click(screen.getByLabelText('I accept the Terms of Service'));
    await user.click(screen.getByLabelText('I have read the Privacy Notice'));
    expect(create).toBeDisabled(); // age attestation still missing
    await user.click(screen.getByLabelText(/minimum age/));
    await waitFor(() => expect(create).toBeEnabled());
    await user.click(screen.getByLabelText(/Offers and news/));
    await user.click(create);

    await waitFor(() => expect(done).toHaveBeenCalled());
    expect(verifyOtp).toHaveBeenLastCalledWith({
      phone: '+250788123456',
      code: '123456',
      deviceLabel: 'Web',
      ageConfirmed: true,
      consents: [
        { purpose: 'terms', version: 3, granted: true }, // current versions come from the API
        { purpose: 'privacy', version: 2, granted: true },
        { purpose: 'marketing', version: 1, granted: true },
      ],
    });
  });
});
