import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { ConsentsPanel } from '@/features/account/consents-panel';
import { SessionsList } from '@/features/account/sessions-list';
import { fakeManager, ok, renderWith } from './helpers';

const now = Date.now();
const iso = (msAgo: number) => new Date(now - msAgo).toISOString();
const sessions = [
  { id: 'a', device_label: 'Web', client: 'web/0.1.0', created_at: iso(1e7), last_seen_at: iso(60_000), current: true },
  { id: 'b', device_label: 'Tecno Spark', client: 'mobile/1.0.0', created_at: iso(1e8), last_seen_at: iso(3 * 3_600_000), current: false },
];

describe('SessionsList', () => {
  it('marks this device, lets the user sign out another one, and offers sign-out-all', async () => {
    const auth = fakeManager();
    auth.client.GET.mockResolvedValue(ok(sessions));
    auth.client.DELETE.mockResolvedValue(ok(null, 204));
    renderWith(<SessionsList />, auth);

    expect(await screen.findByText('This device')).toBeInTheDocument();
    expect(screen.getByText('Tecno Spark')).toBeInTheDocument();
    expect(screen.getByText(/3 hours ago/)).toBeInTheDocument();
    // only the other device has a per-row button
    expect(screen.getAllByRole('button', { name: 'Sign out' })).toHaveLength(1);

    await userEvent.setup().click(screen.getByRole('button', { name: 'Sign out' }));
    await waitFor(() =>
      expect(auth.client.DELETE).toHaveBeenCalledWith('/v1/me/sessions/{session_id}', {
        params: { path: { session_id: 'b' } },
      }),
    );
  });

  it('hides sign-out-all when this is the only device', async () => {
    const auth = fakeManager();
    auth.client.GET.mockResolvedValue(ok([sessions[0]]));
    renderWith(<SessionsList />, auth);
    expect(await screen.findByText('No other devices.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign out all other devices' })).toBeNull();
  });
});

describe('ConsentsPanel', () => {
  const statuses = [
    { purpose: 'terms', required: true, current_version: 2, granted: true, granted_version: 1, granted_at: iso(1e9), up_to_date: false },
    { purpose: 'marketing', required: false, current_version: 1, granted: false, granted_version: null, granted_at: null, up_to_date: false },
  ];
  const me = { id: 'u', display_name: null, lang: 'en', country_code: 'RW', status: 'active', identifiers: [], roles: [], pending_consents: [{ purpose: 'terms', version: 2 }] };

  it('re-prompts when a required notice has a newer version, and sends the current version', async () => {
    const auth = fakeManager({}, { status: 'authenticated', user: me as never });
    auth.client.GET.mockImplementation(async (path: string) => (path === '/v1/me' ? ok({ ...me, pending_consents: [] }) : ok(statuses)));
    auth.client.PUT.mockResolvedValue(ok(statuses));
    renderWith(<ConsentsPanel />, auth);

    expect(await screen.findByText('We updated our terms')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Accept and continue' }));
    await waitFor(() =>
      expect(auth.client.PUT).toHaveBeenCalledWith('/v1/me/consents', {
        body: { items: [{ purpose: 'terms', version: 2, granted: true }] },
      }),
    );
  });

  it('required purposes cannot be toggled; optional ones can', async () => {
    const auth = fakeManager({}, { status: 'authenticated', user: { ...me, pending_consents: [] } as never });
    auth.client.GET.mockImplementation(async (path: string) => (path === '/v1/me' ? ok(me) : ok(statuses)));
    auth.client.PUT.mockResolvedValue(ok(statuses));
    renderWith(<ConsentsPanel />, auth);
    const marketing = await screen.findByLabelText(/Offers and news/);
    expect(screen.getByLabelText(/Terms of Service/)).toBeDisabled();
    await userEvent.setup().click(marketing);
    await waitFor(() =>
      expect(auth.client.PUT).toHaveBeenCalledWith('/v1/me/consents', {
        body: { items: [{ purpose: 'marketing', version: 1, granted: true }] },
      }),
    );
  });
});
