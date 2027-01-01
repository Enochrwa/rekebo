import { messages, translate } from '@rekebo/i18n';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { navEntries } from '@/features/nav/app-nav';
import { StopMessages } from '@/features/notifications/stop';
import { Feed } from '@/features/social/feed';
import { OffersConsent } from '@/features/social/offers';
import { PublicNewsSection, type PublicNews } from '@/features/social/public-news';
import { ShopPosts } from '@/features/social/shop-posts';
import { fakeManager, ok, renderWith } from './helpers';

afterEach(cleanup);

const authed = { status: 'authenticated' as const };
const consent = {
  version: 1,
  lang: 'en',
  text: 'I agree to offers.',
  night_text: 'Also at night.',
  channels: [
    { channel: 'whatsapp', granted: false, night_allowed: false, granted_at: null },
    { channel: 'sms', granted: false, night_allowed: false, granted_at: null },
  ],
  history: [],
  phone_available: true,
  offers_enabled: false,
};

describe('navigation', () => {
  it('shows the feed only when the server switched it on', () => {
    const keys = (on: boolean) => navEntries([], true, 0, 0, 0, on).map((e) => e.key);
    expect(keys(true)).toContain('feed');
    expect(keys(false)).not.toContain('feed');
  });
});

describe('the feed', () => {
  it('invites someone who follows nothing to find a shop', async () => {
    const manager = fakeManager({}, authed);
    manager.client.GET.mockResolvedValue(ok({ items: [], next_cursor: null, following: 0 }));
    renderWith(<Feed />, manager);
    await waitFor(() => expect(screen.getByText('Find a shop')).toBeTruthy());
  });
});

describe('offers consent', () => {
  it('ticks nothing for the person and sends exactly what they chose', async () => {
    const manager = fakeManager({}, authed);
    manager.client.GET.mockResolvedValue(ok(consent));
    manager.client.PUT.mockResolvedValue(ok(consent));
    renderWith(<OffersConsent />, manager);
    const sms = (await screen.findByLabelText('SMS')) as HTMLInputElement;
    expect(screen.getAllByRole('checkbox').every((b) => !(b as HTMLInputElement).checked)).toBe(true);
    fireEvent.click(sms);
    fireEvent.click(screen.getByText('Save choice'));
    await waitFor(() =>
      expect(manager.client.PUT).toHaveBeenCalledWith('/v1/me/marketing-consent', {
        body: { channels: ['sms'], night_allowed: false, version: 1, lang: 'en' },
      }),
    );
  });
});

describe('the stop page', () => {
  it('says which messages the link ends', () => {
    renderWith(<StopMessages token="m-abc-def" />, fakeManager());
    expect(screen.getByRole('heading', { name: 'Stop offers' })).toBeTruthy();
  });
});

describe("a shop's posts", () => {
  it('tells an unverified shop why it cannot post', async () => {
    const manager = fakeManager({}, authed);
    manager.client.GET.mockResolvedValue(ok({ items: [], followers: 2, can_post: false, next_cursor: null }));
    renderWith(<ShopPosts businessId="b1" manage />, manager);
    await waitFor(() => expect(screen.getByText(/Only verified shops can post/)).toBeTruthy());
    expect(screen.queryByText('Publish post')).toBeNull();
  });

  it('shows on the public page with a follow link that needs no script', () => {
    const data = {
      shop_id: 's',
      followers: 3,
      items: [{ id: 'p', kind: 'offer', body: 'Half price screens today', lang: 'en', photos: [], published_at: '2027-01-01T08:00:00Z' }],
    } as unknown as PublicNews;
    render(<PublicNewsSection data={data} slug="mugisha" t={(k, v) => translate(messages.en, k, v)} />);
    expect(screen.getByText('Half price screens today')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Follow this shop' }).getAttribute('href')).toBe('/me/following?shop=mugisha');
  });
});
