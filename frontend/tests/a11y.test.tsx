import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axe from 'axe-core';
import { describe, expect, it } from 'vitest';
import { LegalPage } from '@/features/legal/legal-page';
import { MfaGate, SecurityPanel } from '@/features/auth/mfa';
import { fakeManager, ok, renderWith } from './helpers';

/** Automated accessibility rules (S11-05). Colour contrast needs a real browser: Lighthouse covers it in CI. */
async function violations(node: Element): Promise<string[]> {
  const result = await axe.run(node, { rules: { 'color-contrast': { enabled: false }, region: { enabled: false } } });
  return result.violations.map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(' ')).join(', ')})`);
}

const staff = { status: 'authenticated' as const, user: { id: 'u', roles: ['admin'] } as never };
const status = (over: Record<string, unknown> = {}) => ({ enrolled: true, required: true, verified: false, recovery_codes_left: 10, locked_until: null, ...over });

describe('accessibility rules (axe)', () => {
  it('step-up form', async () => {
    const auth = fakeManager({}, staff);
    auth.client.GET.mockResolvedValue(ok(status()));
    const { container } = renderWith(<MfaGate><p>x</p></MfaGate>, auth);
    await screen.findByLabelText('6-digit code');
    expect(await violations(container)).toEqual([]);
  });

  it('setup screen with its recovery codes', async () => {
    const auth = fakeManager({}, staff);
    auth.client.GET.mockResolvedValue(ok(status({ enrolled: false })));
    auth.client.POST.mockImplementation(async (path: string) =>
      path.endsWith('/enrol') ? ok({ secret: 'JBSWY3DPEHPK3PXP', otpauth_uri: 'otpauth://totp/Rekebo:x?secret=JBSWY3DPEHPK3PXP' })
        : ok({ recovery_codes: ['aaaaa-bbbbb'], status: status({ verified: true }) }));
    const { container } = renderWith(<MfaGate><p>x</p></MfaGate>, auth);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Set up authenticator' }));
    await screen.findByTestId('mfa-secret');
    await waitFor(() => expect(container.querySelector('img')).not.toBeNull());
    expect(await violations(container)).toEqual([]);
    await user.type(screen.getByLabelText('6-digit code'), '654321');
    await user.click(screen.getByRole('button', { name: 'Turn on' }));
    await screen.findByText('aaaaa-bbbbb');
    expect(await violations(container)).toEqual([]);
  });

  it('security panel', async () => {
    const auth = fakeManager({}, staff);
    auth.client.GET.mockResolvedValue(ok(status({ verified: true })));
    const { container } = renderWith(<SecurityPanel />, auth);
    await screen.findByText(/Recovery codes left/);
    expect(await violations(container)).toEqual([]);
  });

  it.each(['privacy', 'terms'] as const)('%s page', async (doc) => {
    const { container } = renderWith(<LegalPage doc={doc} />, fakeManager());
    await screen.findByRole('heading', { level: 1 });
    expect(await violations(container)).toEqual([]);
  });
});
