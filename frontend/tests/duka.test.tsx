import { messages } from '@rekebo/i18n';
import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DukaView } from '@/features/duka/duka-view';
import type { PublicBusiness } from '@/features/duka/meta';

const t = (key: string, values?: Record<string, string | number>) => {
  const raw = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown>)[k], messages.en) as string;
  return raw.replace(/\{(\w+)\}/g, (_, n) => String(values?.[n]));
};
const v = (name: string, w: number, h: number) => ({ url: `https://cdn.test/${name}.webp`, width: w, height: h });
const biz = {
  slug: 'mugisha', public_code: 'ABCDEFGHJKMN', name: 'Mugisha Repair', description: 'We fix <b>screens</b>.\nFast.', lang: 'rw',
  area: { id: 'a', name: 'Gasabo', level: 'district', parent_name: 'City of Kigali' }, address_hint: 'Next to Total',
  location: { lat: -1.94, lng: 30.06 }, timezone: 'Africa/Kigali', contact_phone: '+250788123456', whatsapp_phone: '+250722000111',
  verification_tier: 'none', categories: [{ id: 'c1', slug: 'phones', name: 'Phones & tablets' }],
  hours: [0, 1, 2, 3, 4, 5].map((weekday) => ({ weekday, opens: '08:00', closes: '18:00' })),
  logo: { id: 'l', variants: { sq128: v('logo', 128, 128) } },
  cover: { id: 'c', variants: { w480: v('c480', 480, 320), w960: v('c960', 960, 640), w1600: v('c1600', 1600, 1066), og: v('og', 1200, 630) } },
  photos: [{ id: 'p1', variants: { w480: v('p480', 480, 360), w960: v('p960', 960, 720) } }],
} as unknown as PublicBusiness;
const FRI_10_30 = new Date('2026-12-04T08:30:00Z'); // 10:30 in Kigali

describe('DukaView', () => {
  it('shows who/where, honest verification status and open-now in the shop timezone', () => {
    render(<DukaView biz={biz} t={t} locale="en" now={FRI_10_30} />);
    expect(screen.getByRole('heading', { level: 1, name: 'Mugisha Repair' })).toBeInTheDocument();
    expect(screen.getByText(/Gasabo, City of Kigali · Next to Total/)).toBeInTheDocument();
    expect(screen.getByText('Not yet verified by Rekebo')).toBeInTheDocument();
    expect(screen.getByText(/Open now · until 18:00/)).toBeInTheDocument();
  });

  it('closed outside hours, with the next opening', () => {
    render(<DukaView biz={biz} t={t} locale="en" now={new Date('2026-12-06T10:00:00Z')} />); // Sunday
    expect(screen.getByText(/Closed now · opens Mon 08:00/)).toBeInTheDocument();
  });

  it('call, WhatsApp and directions are real links (work without JavaScript)', () => {
    render(<DukaView biz={biz} t={t} locale="en" now={FRI_10_30} />);
    const nav = within(screen.getByRole('navigation', { name: 'Contact' }));
    expect(nav.getByRole('link', { name: 'Call' })).toHaveAttribute('href', 'tel:+250788123456');
    const wa = nav.getByRole('link', { name: 'WhatsApp' }).getAttribute('href')!;
    expect(wa.startsWith('https://wa.me/250722000111?text=')).toBe(true); // the WhatsApp number, not the call number
    expect(decodeURIComponent(wa)).toContain('Hello Mugisha Repair, I found you on Rekebo.');
    expect(nav.getByRole('link', { name: 'Directions' })).toHaveAttribute('href', expect.stringContaining('destination=-1.94,30.06'));
  });

  it('falls back to the call number for WhatsApp, and hides actions it cannot offer', () => {
    const { unmount } = render(<DukaView biz={{ ...biz, whatsapp_phone: null }} t={t} locale="en" now={FRI_10_30} />);
    expect(screen.getByRole('link', { name: 'WhatsApp' }).getAttribute('href')).toContain('wa.me/250788123456');
    unmount();
    render(<DukaView biz={{ ...biz, contact_phone: null, whatsapp_phone: null, location: null }} t={t} locale="en" now={FRI_10_30} />);
    expect(screen.queryByRole('navigation', { name: 'Contact' })).toBeNull();
  });

  it('renders responsive images with dimensions (no layout shift) and lazy gallery', () => {
    const { container } = render(<DukaView biz={biz} t={t} locale="en" now={FRI_10_30} />);
    const [cover, logo, photo] = Array.from(container.querySelectorAll('img'));
    expect(cover).toHaveAttribute('srcset', expect.stringContaining('960w'));
    expect(cover).toHaveAttribute('width', '960');
    expect(cover).toHaveAttribute('fetchpriority', 'high');
    expect(logo).toHaveAttribute('width', '64');
    expect(photo).toHaveAttribute('loading', 'lazy');
    expect(container.querySelectorAll('img[alt]').length).toBe(3);
  });

  it('highlights today in the hours table and lists services and story as text, never as HTML', () => {
    const { container } = render(<DukaView biz={biz} t={t} locale="en" now={FRI_10_30} />);
    const today = container.querySelector('tr[aria-current="date"]')!;
    expect(today).toHaveTextContent('Friday08:00–18:00');
    expect(screen.getByText('Sunday').closest('tr')).toHaveTextContent('Closed');
    expect(screen.getByText('Phones & tablets')).toBeInTheDocument();
    expect(container.querySelector('b')).toBeNull(); // owner-supplied "<b>" is escaped, not injected
    expect(container.textContent).toContain('We fix <b>screens</b>.');
  });

  it('degrades gracefully for a minimal shop', () => {
    const minimal = { ...biz, description: null, cover: null, logo: null, photos: [], hours: [], categories: [], address_hint: null, location: null } as PublicBusiness;
    const { container } = render(<DukaView biz={minimal} t={t} locale="en" now={FRI_10_30} />);
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument();
    expect(screen.queryByText('Opening hours')).toBeNull();
    expect(screen.queryByText(/Open now|Closed now/)).toBeNull();
    expect(container.querySelectorAll('img')).toHaveLength(0);
  });

  it('speaks French', () => {
    const fr = (key: string, values?: Record<string, string | number>) =>
      (key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown>)[k], messages.fr) as string).replace(/\{(\w+)\}/g, (_, n) => String(values?.[n]));
    render(<DukaView biz={biz} t={fr} locale="fr" now={FRI_10_30} />);
    expect(screen.getByText(/Ouvert · jusqu'à 18:00/)).toBeInTheDocument();
    expect(screen.getByText('vendredi')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Appeler' })).toBeInTheDocument();
  });
});
