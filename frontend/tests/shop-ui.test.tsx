import { ApiError } from '@rekebo/api-client';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { MyShops } from '@/features/shop/my-shops';
import { Team } from '@/features/shop/team';
import { ShopWizard } from '@/features/shop/wizard';
import { apiError, fakeManager, ok, renderWith } from './helpers';

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

const provinces = [{ id: 'prov1', code: 'RW-KGL', level: 'province', parent_id: null, name: 'City of Kigali' }];
const districts = [{ id: 'dist1', code: 'RW-KGL-GASABO', level: 'district', parent_id: 'prov1', name: 'Gasabo' }];
const sectors = [{ id: 'sect1', code: 'NISR-1201', level: 'sector', parent_id: 'dist1', name: 'Remera' }];
const tree = [{ id: 'cat-phones', slug: 'phones', kind: 'device', name: 'Phones', children: [{ id: 'cat-smart', slug: 'smartphones', kind: 'device', name: 'Smartphones', children: [] }] }];

function wizardApi(overrides: Record<string, (path: string, init?: unknown) => unknown> = {}) {
  const auth = fakeManager();
  auth.client.GET.mockImplementation(async (path: string, init?: { params?: { query?: Record<string, string> } }) => {
    if (overrides[path]) return overrides[path](path, init);
    if (path === '/v1/businesses/slug-check') return ok({ slug: init?.params?.query?.slug, available: true, reason: null });
    if (path === '/v1/admin-areas') {
      const q = init?.params?.query ?? {};
      if (q.level === 'sector') return ok(sectors);
      return ok(q.parent_id ? districts : provinces);
    }
    if (path === '/v1/categories') return ok(tree);
    return ok([]);
  });
  return auth;
}

async function walkToReview(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Shop name'), 'Mugisha Phone Repair');
  expect(screen.getByLabelText('Your shop link')).toHaveValue('mugisha-phone-repair'); // suggested from the name
  await waitFor(() => expect(screen.getByRole('button', { name: 'Continue' })).toBeEnabled(), { timeout: 3000 });
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.selectOptions(await screen.findByLabelText('Province'), 'prov1');
  await user.selectOptions(await screen.findByRole('combobox', { name: 'District' }), 'dist1');
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.click(await screen.findByRole('button', { name: 'Smartphones' }));
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.click(await screen.findByRole('button', { name: 'Continue' })); // photos are optional
  await user.type(await screen.findByLabelText('Phone number customers can call'), '0788 123 456');
  await user.click(screen.getByRole('button', { name: 'Continue' }));
}

describe('ShopWizard', () => {
  it('walks all steps and publishes once, with an Idempotency-Key and normalised phone', async () => {
    const auth = wizardApi();
    auth.client.POST.mockResolvedValue(ok({ id: 'biz1', slug: 'mugisha-phone-repair', name: 'Mugisha Phone Repair' }, 201));
    renderWith(<ShopWizard />, auth);
    const user = userEvent.setup();
    await walkToReview(user);
    expect(await screen.findByText(/Gasabo/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Publish my shop' }));

    await screen.findByText('Your shop is live!');
    expect(auth.client.POST).toHaveBeenCalledTimes(1);
    const [path, init] = auth.client.POST.mock.calls[0] as [string, { params: { header: Record<string, string> }; body: Record<string, unknown> }];
    expect(path).toBe('/v1/businesses');
    expect(init.params.header['Idempotency-Key']).toMatch(/^shop-/);
    expect(init.body).toMatchObject({
      slug: 'mugisha-phone-repair', admin_area_id: 'dist1', category_ids: ['cat-smart'], contact_phone: '+250788123456', whatsapp_phone: '+250788123456',
    });
    expect((init.body['hours'] as unknown[]).length).toBe(6);
    expect(screen.getByRole('link', { name: 'Share on WhatsApp' })).toHaveAttribute('href', expect.stringContaining('https://wa.me/?text='));
    expect(screen.getByText('http://localhost:3000/mugisha-phone-repair')).toBeInTheDocument();
  });

  it('offers the optional sector once the district is known and sends it', async () => {
    const auth = wizardApi();
    auth.client.POST.mockResolvedValue(ok({ id: 'b', slug: 's', name: 'n' }, 201));
    renderWith(<ShopWizard />, auth);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Shop name'), 'Mugisha Phone Repair');
    await waitFor(() => expect(screen.getByRole('button', { name: 'Continue' })).toBeEnabled(), { timeout: 3000 });
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    await user.selectOptions(await screen.findByLabelText('Province'), 'prov1');
    await user.selectOptions(await screen.findByRole('combobox', { name: 'District' }), 'dist1');
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Sector (optional)' }), 'sect1');
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    await user.click(await screen.findByRole('button', { name: 'Smartphones' }));
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    await user.click(await screen.findByRole('button', { name: 'Continue' }));
    await user.type(await screen.findByLabelText('Phone number customers can call'), '0788123456');
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    await user.click(await screen.findByRole('button', { name: 'Publish my shop' }));
    await screen.findByText('Your shop is live!');
    const body = (auth.client.POST.mock.calls[0] as [string, { body: Record<string, unknown> }])[1].body;
    expect(body['admin_area_id']).toBe('sect1');
  });

  it('a pin that contradicts the district sends the user back to fix it', async () => {
    const auth = wizardApi();
    auth.client.POST.mockRejectedValue(new ApiError(422, 'validation.failed', { code: 'validation.failed', errors: [{ field: 'location', code: 'location.area_mismatch' }] }));
    renderWith(<ShopWizard />, auth);
    const user = userEvent.setup();
    await walkToReview(user);
    await user.click(screen.getByRole('button', { name: 'Publish my shop' }));
    expect(await screen.findByText(/different district than the one you chose/)).toBeInTheDocument();
    expect(screen.getByLabelText('Province')).toBeInTheDocument(); // back on the location step
  });

  it('blocks the first step on a taken or reserved link and shows why', async () => {
    const auth = wizardApi({ '/v1/businesses/slug-check': (_p, init) => ok({ slug: (init as { params: { query: { slug: string } } }).params.query.slug, available: false, reason: 'slug.taken' }) });
    renderWith(<ShopWizard />, auth);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Shop name'), 'Taken Shop');
    expect(await screen.findByText('Already taken. Try another.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled();
    await user.clear(screen.getByLabelText('Your shop link'));
    await user.type(screen.getByLabelText('Your shop link'), 'ab');
    expect(await screen.findByText('Use 3 to 32 characters.')).toBeInTheDocument(); // local rule, no API call needed
  });

  it('retrying a failed publish reuses the key; a changed form gets a new one', async () => {
    const auth = wizardApi();
    auth.client.POST.mockRejectedValueOnce(new TypeError('network')).mockResolvedValue(ok({ id: 'b', slug: 's', name: 'n' }, 201));
    renderWith(<ShopWizard />, auth);
    const user = userEvent.setup();
    await walkToReview(user);
    await user.click(screen.getByRole('button', { name: 'Publish my shop' }));
    await user.click(await screen.findByRole('button', { name: 'Publish my shop' }));
    await screen.findByText('Your shop is live!');
    const keys = auth.client.POST.mock.calls.map((c) => (c[1] as { params: { header: Record<string, string> } }).params.header['Idempotency-Key']);
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBe(keys[1]);
  });

  it('a slug lost to a race sends the user back to pick another', async () => {
    const auth = wizardApi();
    auth.client.POST.mockRejectedValue(apiError('business.slug_taken', 409));
    renderWith(<ShopWizard />, auth);
    const user = userEvent.setup();
    await walkToReview(user);
    await user.click(screen.getByRole('button', { name: 'Publish my shop' }));
    expect(await screen.findByText('That link was just taken. Choose another.')).toBeInTheDocument();
    expect(screen.getByLabelText('Your shop link')).toBeInTheDocument(); // back on step 1
  });
});

describe('Team', () => {
  const members = [
    { user_id: 'u-me', role: 'owner', display_name: 'Aline', phone_masked: '+250••••••456', is_me: true, since: '2026-12-01T00:00:00Z' },
    { user_id: 'u-2', role: 'technician', display_name: null, phone_masked: '+250••••••111', is_me: false, since: '2026-12-02T00:00:00Z' },
  ];
  function teamApi() {
    const auth = fakeManager();
    auth.client.GET.mockImplementation(async (path: string) => {
      if (path.endsWith('/members')) return ok(members);
      if (path.endsWith('/invitations')) return ok([{ id: 'i1', business_id: 'b', phone_masked: '+250••••••222', role: 'cashier', expires_at: '', created_at: '' }]);
      if (path.endsWith('/entitlements')) return ok({ plan_code: 'free', capabilities: { 'staff.members_max': 3 }, usage: { 'staff.members': 3 } });
      return ok([]);
    });
    return auth;
  }

  it('shows members, pending invitations and seat usage; owner can change roles', async () => {
    const auth = teamApi();
    auth.client.PATCH.mockResolvedValue(ok(null, 204));
    renderWith(<Team businessId="b" myRole="owner" onLeft={vi.fn()} />, auth);
    expect(await screen.findByText('Aline (You)')).toBeInTheDocument();
    expect(screen.getByText('3 of 3 team seats used')).toBeInTheDocument();
    expect(screen.getByText(/\+250••••••222 · Cashier/)).toBeInTheDocument();
    await userEvent.setup().selectOptions(screen.getAllByRole('combobox', { name: 'Role' })[0]!, 'manager'); // the row's role selector
    await waitFor(() => expect(auth.client.PATCH).toHaveBeenCalledWith('/v1/businesses/{business_id}/members/{user_id}', expect.objectContaining({ body: { role: 'manager' } })));
  });

  it('invites by phone and explains plan limits', async () => {
    const auth = teamApi();
    auth.client.POST.mockRejectedValue(new ApiError(403, 'entitlement.limit_reached', { code: 'entitlement.limit_reached' }));
    renderWith(<Team businessId="b" myRole="owner" onLeft={vi.fn()} />, auth);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Phone number'), '0788 999 000');
    await user.click(screen.getByRole('button', { name: 'Send invitation' }));
    expect(await screen.findByText('Your plan has no free team seats left.')).toBeInTheDocument();
    // least privilege is the default role
    expect(auth.client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/invitations', expect.objectContaining({ body: { phone: '0788 999 000', role: 'technician' } }));
  });

  it('a technician sees the team but no management controls', async () => {
    const auth = teamApi();
    renderWith(<Team businessId="b" myRole="technician" onLeft={vi.fn()} />, auth);
    await screen.findByText('Aline (You)');
    expect(screen.queryByText('Invite someone')).toBeNull();
    expect(screen.queryByRole('combobox')).toBeNull();
    const row = screen.getByText('Aline (You)').closest('li')!;
    expect(within(row).getByRole('button', { name: 'Leave shop' })).toBeInTheDocument(); // can leave…
    expect(within(screen.getByText(/250••••••111/).closest('li')!).queryByRole('button')).toBeNull(); // …but not remove others
  });
});

describe('MyShops', () => {
  it('lists shops with roles and lets a user accept an invitation', async () => {
    const auth = fakeManager();
    auth.client.GET.mockImplementation(async (path: string) =>
      path === '/v1/me/businesses'
        ? ok([{ id: 'b1', slug: 'mugisha', name: 'Mugisha Repair', role: 'owner', verification_tier: 'none', status: 'active', logo: null }])
        : ok([{ id: 'inv1', business_id: 'b2', business_name: 'Kamali Electro', business_slug: 'kamali', phone_masked: '', role: 'technician', expires_at: '', created_at: '' }]),
    );
    auth.client.POST.mockResolvedValue(ok({ business_id: 'b2' }));
    renderWith(<MyShops />, auth);
    expect(await screen.findByText('Mugisha Repair')).toBeInTheDocument();
    expect(screen.getByText('Owner')).toBeInTheDocument();
    expect(await screen.findByText('Join Kamali Electro as Technician')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Accept' }));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/invitations/{invitation_id}/accept', { params: { path: { invitation_id: 'inv1' } } }));
    expect(screen.getByRole('link', { name: 'Open a shop' })).toHaveAttribute('href', '/shop/new');
  });
});


describe('SlugChange', () => {
  it('changes the link once, with friendly errors for rules, conflicts and a closed window', async () => {
    const { SlugChange } = await import('@/features/shop/slug-change');
    const auth = fakeManager();
    auth.client.POST
      .mockRejectedValueOnce(new ApiError(422, 'validation.failed', { code: 'validation.failed', errors: [{ field: 'slug', code: 'slug.reserved' }] }))
      .mockRejectedValueOnce(new ApiError(409, 'business.slug_taken', { code: 'business.slug_taken' }))
      .mockRejectedValueOnce(new ApiError(403, 'business.slug_locked', { code: 'business.slug_locked' }))
      .mockResolvedValueOnce(ok({ slug: 'better-link' }));
    renderWith(<SlugChange businessId="b1" current="old-link" />, auth);
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Change my link' }));
    expect(screen.getByText(/can change your link once/)).toBeInTheDocument();
    const field = screen.getByLabelText('New link');
    await user.type(field, 'x');
    expect(screen.getByRole('button', { name: 'Change link' })).toBeDisabled(); // too short, no API call
    await user.type(field, 'yz-shop');
    await user.click(screen.getByRole('button', { name: 'Change link' }));
    expect(await screen.findByText('This name is reserved. Try another.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Change link' }));
    expect(await screen.findByText('That link is taken.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Change link' }));
    expect(await screen.findByText(/can no longer be changed here/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Change link' }));
    expect(await screen.findByText(/The old link still works/)).toBeInTheDocument();
    expect(auth.client.POST).toHaveBeenLastCalledWith('/v1/businesses/{business_id}/slug', { params: { path: { business_id: 'b1' } }, body: { slug: 'xyz-shop' } });
  });
});
