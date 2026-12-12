import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { messages, translate } from '@rekebo/i18n';
import { renderToString } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { AdminStats } from '@/features/admin/stats';
import { VerificationQueue } from '@/features/admin/queue';
import { AgentHome } from '@/features/agent/agent-home';
import { AgentVisit } from '@/features/agent/visit';
import { ItemList } from '@/features/catalogue/item-list';
import { ClaimsList } from '@/features/claims/claims';
import { Catalogue } from '@/features/duka/catalogue';
import { FindPage } from '@/features/find/find-page';
import { VerificationPanel } from '@/features/verification/verification-panel';
import { fakeManager, ok, renderWith } from './helpers';
import type { ApiClient } from '@rekebo/api-client';

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }), usePathname: () => '/', useParams: () => ({}) }));
vi.mock('@/features/find/map-view', () => ({ default: ({ shops }: { shops: unknown[] }) => <div data-testid="map">{shops.length} markers</div> }));

const NOW = new Date('2026-12-10T12:00:00Z');
const shop = (over: Record<string, unknown> = {}) => ({
  id: 's1', slug: 'mugisha', name: 'Mugisha Repair', verification_tier: 'verified', area_name: 'Gasabo', address_hint: null, categories: ['Phones'],
  logo: null, location: { lat: -1.94, lng: 30.06 }, contact_phone: '+250788123456', whatsapp_phone: null, distance_m: 1200, distance_is_approximate: true, score: 1,
  matched_items: [{ id: 'i1', title: 'iPhone 12 screen', type: 'service', price_min: 40000, price_max: 55000, freshness: 'stale' }], ...over,
});

function publicClient(pages: unknown[]) {
  let n = 0;
  return {
    GET: vi.fn(async (path: string) => {
      if (path === '/v1/public/search') return ok(pages[Math.min(n++, pages.length - 1)]);
      if (path === '/v1/admin-areas') return ok([{ id: 'd1', name: 'Gasabo' }]);
      return ok([]);
    }),
  } as unknown as ApiClient & { GET: ReturnType<typeof vi.fn> };
}

describe('Find page', () => {
  it('renders results with tier, approximate distance, freshness, contact buttons; loads more; toggles lazy map', async () => {
    const client = publicClient([{ shops: [shop()], terms: [], next_cursor: 'c2' }, { shops: [shop({ id: 's2', slug: 'b', name: 'Second Shop' })], terms: [], next_cursor: null }]);
    renderWith(<FindPage client={client} now={() => NOW} />, fakeManager());
    expect(await screen.findByText('Mugisha Repair')).toBeInTheDocument();
    expect(screen.getByText('Verified by Rekebo')).toBeInTheDocument();
    expect(screen.getByText(/approx\. 1\.2 km away/)).toBeInTheDocument();
    expect(screen.getByText('May be outdated')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Call' })).toHaveAttribute('href', 'tel:+250788123456');
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Load more' }));
    expect(await screen.findByText('Second Shop')).toBeInTheDocument();
    expect(screen.queryByTestId('map')).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Show map' }));
    expect(await screen.findByTestId('map')).toHaveTextContent('2 markers');
  });

  it('shows an empty state and a graceful message when location is denied', async () => {
    const client = publicClient([{ shops: [], terms: [], next_cursor: null }]);
    Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { getCurrentPosition: (_ok: unknown, err: (e: { code: number }) => void) => err({ code: 1 }) } });
    renderWith(<FindPage client={client} />, fakeManager());
    expect(await screen.findByText('No shops found')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Use my location' }));
    expect(await screen.findByText(/Location is blocked/)).toBeInTheDocument();
  });

  it('shows a retryable error', async () => {
    const client = { GET: vi.fn(async (p: string) => (p === '/v1/public/search' ? { error: {}, response: new Response(null, { status: 500 }) } : ok([]))) } as unknown as ApiClient;
    renderWith(<FindPage client={client} />, fakeManager());
    expect(await screen.findByText(/could not load shops/)).toBeInTheDocument();
  });
});

describe('public catalogue (server-rendered)', () => {
  it('renders price range, grade, freshness chip and stock without any client JS', () => {
    const t = (k: string, v?: Record<string, string | number>) => translate(messages.en, k, v);
    const html = renderToString(
      <Catalogue slug="mugisha" locale="en" now={NOW} t={t} nextCursor="abc" items={[{
        id: 'i1', type: 'device', category: { id: 'c', slug: 's', name: 'Phones' }, title: 'Tecno Spark 10', description: null, lang: 'en', price_min: 150000, price_max: 170000, currency: 'RWF',
        grade: 'like_new', in_stock: true, last_confirmed_at: '2026-12-08T12:00:00Z', freshness: 'fresh', photos: [{ id: 'p', variants: { w480: { url: 'https://cdn/x.webp', width: 480, height: 360 } } }],
      }]} />,
    );
    expect(html).toContain('150,000 – 170,000 RWF');
    expect(html).toContain('Like new');
    expect(html).toContain('In stock');
    expect(html).toMatch(/Price confirmed .* ago/);
    expect(html).toContain('href="/mugisha?cursor=abc#catalogue"');
    expect(html).not.toContain('<script');
  });
});

describe('catalogue list', () => {
  it('confirms a price and archives', async () => {
    const auth = fakeManager({}, { status: 'authenticated' });
    const item = { id: 'i1', type: 'service', title: 'Screen swap', category: { id: 'c', slug: 's', name: 'Phones' }, price_min: 1000, price_max: 2000, status: 'active', freshness: 'ok', last_confirmed_at: '2026-12-01T00:00:00Z', photos: [], stock: null };
    auth.client.GET.mockResolvedValue(ok({ items: [item], next_cursor: null }));
    auth.client.POST.mockResolvedValue(ok({}));
    renderWith(<ItemList businessId="b1" now={() => NOW} />, auth);
    expect(await screen.findByText('Screen swap')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Still correct' }));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/items/{item_id}/confirm', expect.anything()));
  });
});

describe('claims', () => {
  const claim = { id: 'cl1', business_id: 'b1', business_name: 'Kigali Fix', business_slug: 'kigali-fix', expires_at: '2026-12-20T00:00:00Z', created_at: '2026-12-01T00:00:00Z' };
  it('accepts a claim', async () => {
    const auth = fakeManager({}, { status: 'authenticated' });
    auth.client.GET.mockResolvedValue(ok([claim]));
    auth.client.POST.mockResolvedValue(ok({}));
    renderWith(<ClaimsList />, auth);
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Yes, this is my shop' }));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/me/claims/{claim_id}/accept', { params: { path: { claim_id: 'cl1' } } }));
  });
  it('declines a claim', async () => {
    const auth = fakeManager({}, { status: 'authenticated' });
    auth.client.GET.mockResolvedValue(ok([claim]));
    auth.client.POST.mockResolvedValue({ data: undefined, response: new Response(null, { status: 204 }) });
    renderWith(<ClaimsList />, auth);
    await userEvent.setup().click(await screen.findByRole('button', { name: 'No, this is not my shop' }));
    await waitFor(() => expect(auth.client.POST).toHaveBeenCalledWith('/v1/me/claims/{claim_id}/decline', { params: { path: { claim_id: 'cl1' } } }));
  });
});

describe('verification panel', () => {
  it('explains the badge cannot be bought and blocks a request with fewer than 2 files', async () => {
    const auth = fakeManager({}, { status: 'authenticated' });
    auth.client.GET.mockResolvedValue(ok({ tier: 'basic', tier_since: null, open_request: null, requests: [], events: [] }));
    renderWith(<VerificationPanel businessId="b1" isOwner />, auth);
    expect(await screen.findByText(/cannot be bought/)).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Send request' }));
    expect(await screen.findByText('Add at least 2 photos or documents.')).toBeInTheDocument();
    expect(auth.client.POST).not.toHaveBeenCalled();
  });
  it('lets the owner answer needs_info and withdraw', async () => {
    const auth = fakeManager({}, { status: 'authenticated' });
    auth.client.GET.mockResolvedValue(ok({ tier: 'none', tier_since: null, requests: [], events: [], open_request: { id: 'r1', status: 'needs_info', evidence_count: 2, decision_note: 'ID is blurry', requested_tier: 'verified', source: 'owner', created_at: '2026-12-01T00:00:00Z', decision_reason: null, qa_state: null } }));
    renderWith(<VerificationPanel businessId="b1" isOwner />, auth);
    expect(await screen.findByText(/ID is blurry/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Withdraw my request' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Send to reviewer' })).toBeDisabled();
  });
});

describe('admin', () => {
  it('renders stats tiles', async () => {
    const auth = fakeManager({}, { status: 'authenticated' });
    auth.client.GET.mockResolvedValue(ok({ businesses_total: 12, businesses_by_tier: { none: 9, verified: 3 }, verification_queue: 4, qa_pending: 1, items_live: 80, kits_available: 5, kits_assigned: 2 }));
    renderWith(<AdminStats />, auth);
    expect(await screen.findByText('12')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Awaiting review/ })).toHaveAttribute('href', '/admin/queue');
  });
  it('queue lists requests and switches to the QA tab with qa_pending', async () => {
    const auth = fakeManager({}, { status: 'authenticated' });
    auth.client.GET.mockResolvedValue(ok({ items: [{ id: 'r1', business_id: 'b', business_name: 'Kigali Fix', business_slug: 'k', current_tier: 'basic', requested_tier: 'verified', status: 'pending', source: 'owner', created_at: '2026-12-01T00:00:00Z', evidence_count: 2, qa_state: null }], next_cursor: null }));
    renderWith(<VerificationQueue />, auth);
    expect(await screen.findByText('Kigali Fix')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('tab', { name: 'QA pending' }));
    await waitFor(() => expect(auth.client.GET).toHaveBeenLastCalledWith('/v1/admin/verification-queue', { params: { query: { qa_pending: true } } }));
  });
});

describe('agent', () => {
  it('lists onboarded shops with claim status', async () => {
    const auth = fakeManager({}, { status: 'authenticated' });
    auth.client.GET.mockResolvedValue(ok([{ business_id: 'b1', name: 'Remera Fix', slug: 'remera', tier: 'none', status: 'active', claim_status: 'pending_claim', claim_expires_at: '2026-12-30T00:00:00Z', owner_phone_masked: '+2507•••••56', created_at: '2026-12-01T00:00:00Z' }]));
    renderWith(<AgentHome />, auth);
    expect(await screen.findByText('Remera Fix')).toBeInTheDocument();
    expect(screen.getByText(/Waiting for owner/)).toBeInTheDocument();
  });
  it('blocks a pass without 3 photos and consent, listing every rule in friendly words', async () => {
    const auth = fakeManager({}, { status: 'authenticated' });
    auth.client.GET.mockResolvedValue(ok({ id: 'b1', name: 'Remera Fix', verification_tier: 'none', address_hint: null }));
    renderWith(<AgentVisit businessId="b1" />, auth);
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Save visit' }));
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText(/at least 3 photos/)).toBeInTheDocument();
    expect(within(alert).getByText(/owner's consent/)).toBeInTheDocument();
    expect(within(alert).getByText(/GPS position/)).toBeInTheDocument();
    expect(auth.client.POST).not.toHaveBeenCalled();
  });
});
