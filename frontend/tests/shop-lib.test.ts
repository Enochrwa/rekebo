import { describe, expect, it } from 'vitest';
import { buildJsonLd, buildMetadata, headTags, jsonLdString, type PublicBusiness } from '@/features/duka/meta';
import { DAYS, PRESET_EVERY, PRESET_WEEK, openStatus, toHourPayload, weekdayName } from '@/features/shop/hours';
import { fitWithin } from '@/features/shop/images';
import { directionsUrl, shopUrl, telHref, whatsappChat, whatsappShare } from '@/features/shop/share';
import { slugErrorKey, slugify } from '@/features/shop/slug';
import { MAX_CATEGORIES, buildCreateBody, initialState, reducer, stepError } from '@/features/shop/wizard-state';

describe('slugify', () => {
  it.each([
    ['Mugisha Phone Repair', 'mugisha-phone-repair'],
    ['Café Mugisha — Kigali!', 'cafe-mugisha-kigali'],
    ['  --Ubuntu  Électro--  ', 'ubuntu-electro'],
    ['A'.repeat(50), 'a'.repeat(32)],
    ['ab', ''],
    ['!!!', ''],
    ['Réparation à Nyamirambo & Gikondo, vraiment la meilleure', 'reparation-a-nyamirambo-gikondo'],
  ])('%s → %s', (input, out) => expect(slugify(input)).toBe(out));
  it('never ends with a hyphen after truncation', () => expect(slugify('x'.repeat(31) + ' yyyy')).toBe('x'.repeat(31)));
  it('maps server reasons to i18n keys', () => {
    expect(slugErrorKey('slug.reserved')).toBe('wizard.basics.slugErrors.reserved');
    expect(slugErrorKey('slug.taken')).toBe('wizard.basics.slugErrors.taken');
    expect(slugErrorKey('weird')).toBe('wizard.basics.slugErrors.format');
  });
});

describe('opening hours', () => {
  const week = toHourPayload(PRESET_WEEK());
  // 2026-12-04 is a Friday. Kigali is UTC+2 all year.
  const at = (iso: string) => new Date(iso);
  it('payload skips closed days', () => {
    expect(week).toHaveLength(6);
    expect(week.find((h) => h.weekday === 6)).toBeUndefined();
    expect(toHourPayload(PRESET_EVERY())).toHaveLength(7);
    const bad = PRESET_WEEK();
    bad[0] = { open: true, opens: '18:00', closes: '08:00' };
    expect(toHourPayload(bad).find((h) => h.weekday === 0)).toBeUndefined();
  });
  it('is open during the day in the SHOP timezone, not the visitor’s', () => {
    expect(openStatus(week, 'Africa/Kigali', at('2026-12-04T08:30:00Z'))).toEqual({ open: true, until: '18:00' }); // 10:30 local
    expect(openStatus(week, 'Africa/Kigali', at('2026-12-04T05:30:00Z')).open).toBe(false); // 07:30 local
  });
  it('closed at/after closing time, and finds the next opening', () => {
    expect(openStatus(week, 'Africa/Kigali', at('2026-12-04T16:00:00Z'))).toEqual({ open: false, next: { weekday: 5, time: '08:00' } }); // Fri 18:00 → Sat
    // Saturday evening → Sunday is closed → Monday
    expect(openStatus(week, 'Africa/Kigali', at('2026-12-05T17:00:00Z')).next).toEqual({ weekday: 0, time: '08:00' });
    // before opening the same day
    expect(openStatus(week, 'Africa/Kigali', at('2026-12-04T05:00:00Z')).next).toEqual({ weekday: 4, time: '08:00' });
  });
  it('handles a lunch break and a shop with no hours', () => {
    const split = [{ weekday: 4, opens: '08:00', closes: '12:30' }, { weekday: 4, opens: '14:00', closes: '18:00' }];
    expect(openStatus(split, 'Africa/Kigali', at('2026-12-04T11:00:00Z'))).toEqual({ open: false, next: { weekday: 4, time: '14:00' } }); // 13:00
    expect(openStatus([], 'Africa/Kigali', at('2026-12-04T10:00:00Z'))).toEqual({ open: false });
    expect(DAYS).toHaveLength(7);
  });
  it('weekday names follow the locale', () => {
    expect(weekdayName(0, 'en')).toBe('Monday');
    expect(weekdayName(4, 'fr')).toBe('vendredi');
    expect(weekdayName(6, 'en', 'short')).toBe('Sun');
  });
});

describe('images and sharing', () => {
  it('fitWithin never upscales and keeps the aspect ratio', () => {
    expect(fitWithin(4000, 3000, 1600)).toEqual({ width: 1600, height: 1200 });
    expect(fitWithin(3000, 4000, 1600)).toEqual({ width: 1200, height: 1600 });
    expect(fitWithin(800, 600, 1600)).toEqual({ width: 800, height: 600 });
    expect(fitWithin(1, 5000, 512).width).toBe(1);
  });
  it('builds share links', () => {
    expect(shopUrl('https://rekebo.rw/', 'mugisha')).toBe('https://rekebo.rw/mugisha');
    expect(whatsappShare('Hi & bye')).toBe('https://wa.me/?text=Hi%20%26%20bye');
    expect(whatsappChat('+250 788 123 456', 'Muraho')).toBe('https://wa.me/250788123456?text=Muraho');
    expect(telHref('+250 788-123 456')).toBe('tel:+250788123456');
    expect(directionsUrl(-1.94, 30.06)).toContain('destination=-1.94,30.06');
  });
});

describe('wizard state', () => {
  it('the link follows the name until the owner edits it', () => {
    let s = reducer(initialState(), { type: 'name', name: 'Mugisha Repair' });
    expect(s.slug).toBe('mugisha-repair');
    s = reducer(s, { type: 'slug', slug: 'My Own Link' });
    expect(s.slug).toBe('my-own-link');
    s = reducer(s, { type: 'name', name: 'Totally Different' });
    expect(s.slug).toBe('my-own-link'); // hand-edited links are never overwritten
  });
  it('limits categories and toggles', () => {
    let s = initialState();
    for (let i = 0; i < MAX_CATEGORIES + 3; i++) s = reducer(s, { type: 'toggleCategory', id: `c${i}` });
    expect(s.categoryIds).toHaveLength(MAX_CATEGORIES);
    s = reducer(s, { type: 'toggleCategory', id: 'c0' });
    expect(s.categoryIds).toHaveLength(MAX_CATEGORIES - 1);
  });
  it('step gates', () => {
    const s = { ...initialState(), name: 'Mu', districtId: 'd', categoryIds: ['c'], phone: '0788 123 456' };
    expect(stepError('basics', s, 'available')).toBeNull();
    expect(stepError('basics', s, 'checking')).not.toBeNull();
    expect(stepError('basics', s, 'slug.taken')).not.toBeNull();
    expect(stepError('basics', { ...s, name: 'M' }, 'available')).not.toBeNull();
    expect(stepError('where', { ...s, districtId: '' }, 'idle')).not.toBeNull();
    expect(stepError('services', { ...s, categoryIds: [] }, 'idle')).not.toBeNull();
    expect(stepError('contact', s, 'idle')).toBeNull();
    expect(stepError('contact', { ...s, phone: '' }, 'idle')).not.toBeNull(); // needs at least one way to reach you
    expect(stepError('contact', { ...s, phone: '12' }, 'idle')).not.toBeNull();
    expect(stepError('contact', { ...s, sameWhatsapp: false, whatsapp: 'x' }, 'idle')).not.toBeNull();
    expect(stepError('contact', { ...s, phone: '', sameWhatsapp: false, whatsapp: '0788123456' }, 'idle')).toBeNull();
    expect(stepError('look', s, 'idle')).toBeNull();
  });
  it('sends the sector when one is chosen, else the district', () => {
    const base = { ...initialState(), name: 'Mu', slug: 'mugisha', districtId: 'd1', categoryIds: ['c'], phone: '0788123456' };
    expect(buildCreateBody(base).admin_area_id).toBe('d1');
    expect(buildCreateBody({ ...base, sectorId: 's9' }).admin_area_id).toBe('s9');
  });
  it('builds the API body with normalised phones and media ids', () => {
    const s = {
      ...initialState('fr'), name: ' Mugisha ', slug: 'mugisha', districtId: 'd1', categoryIds: ['c1'], phone: '0788 123 456',
      hint: ' near market ', story: '', location: { lat: -1.9, lng: 30.1 },
      logo: { id: 'L', previewUrl: '' }, photos: [{ id: 'P1', previewUrl: '' }],
    };
    const body = buildCreateBody(s);
    expect(body).toMatchObject({
      name: 'Mugisha', lang: 'fr', admin_area_id: 'd1', address_hint: 'near market', description: null,
      contact_phone: '+250788123456', whatsapp_phone: '+250788123456', logo_media_id: 'L', cover_media_id: null, photo_media_ids: ['P1'],
    });
    expect(body.hours).toHaveLength(6);
    expect(buildCreateBody({ ...s, sameWhatsapp: false, whatsapp: '' }).whatsapp_phone).toBeNull();
  });
});

describe('public page metadata', () => {
  const biz = {
    slug: 'mugisha', public_code: 'ABCDEFGHJKMN', name: 'Mugisha Repair', description: 'We fix screens.', lang: 'rw',
    area: { id: 'a', name: 'Gasabo', level: 'district', parent_name: 'Umujyi wa Kigali' }, address_hint: null,
    location: { lat: -1.94, lng: 30.06 }, timezone: 'Africa/Kigali', contact_phone: '+250788123456', whatsapp_phone: null,
    verification_tier: 'none', categories: [{ id: 'c', slug: 'phones', name: 'Phones' }],
    hours: [{ weekday: 0, opens: '08:00', closes: '18:00' }],
    logo: { id: 'l', variants: { sq256: { url: 'https://cdn/l.webp', width: 256, height: 256 } } },
    cover: { id: 'c', variants: { og: { url: 'https://cdn/og.jpg', width: 1200, height: 630 } } }, photos: [],
  } as unknown as PublicBusiness;
  it('produces OpenGraph/Twitter tags WhatsApp can use', () => {
    const m = buildMetadata(biz, 'https://rekebo.rw/');
    expect(m.title).toBe('Mugisha Repair · Gasabo');
    expect(m.alternates?.canonical).toBe('https://rekebo.rw/mugisha');
    expect(m.openGraph).toMatchObject({ url: 'https://rekebo.rw/mugisha', images: [{ url: 'https://cdn/og.jpg', width: 1200, height: 630 }] });
    expect(m.twitter).toMatchObject({ card: 'summary_large_image' });
  });
  it('falls back to the logo, then to a text-only card; description falls back to services', () => {
    const noCover = buildMetadata({ ...biz, cover: null, description: null }, 'https://rekebo.rw');
    expect(noCover.openGraph?.images).toEqual([{ url: 'https://cdn/l.webp', width: 256, height: 256, alt: 'Mugisha Repair' }]);
    expect(noCover.description).toBe('Phones');
    expect(buildMetadata({ ...biz, cover: null, logo: null }, 'https://rekebo.rw').twitter).toMatchObject({ card: 'summary' });
  });
  it('flattens to the <meta>/<link> tags a link-preview crawler reads', () => {
    const tags = headTags(buildMetadata(biz, 'https://rekebo.rw'));
    const find = (k: string, v: string) => tags.find((t) => t.attrs['name'] === v || t.attrs['property'] === v || (k === 'rel' && t.attrs['rel'] === v));
    expect(find('p', 'og:image')?.attrs['content']).toBe('https://cdn/og.jpg');
    expect(find('p', 'og:image:width')?.attrs['content']).toBe('1200');
    expect(find('n', 'twitter:card')?.attrs['content']).toBe('summary_large_image');
    expect(find('rel', 'canonical')?.attrs['href']).toBe('https://rekebo.rw/mugisha');
    const textOnly = headTags(buildMetadata({ ...biz, cover: null, logo: null }, 'https://rekebo.rw'));
    expect(textOnly.some((t) => t.attrs['property'] === 'og:image')).toBe(false);
  });
  it('JSON-LD describes the business and cannot break out of the script tag', () => {
    const ld = buildJsonLd(biz, 'https://rekebo.rw');
    expect(ld).toMatchObject({ '@type': 'LocalBusiness', telephone: '+250788123456', geo: { latitude: -1.94 } });
    expect((ld['openingHoursSpecification'] as unknown[])[0]).toMatchObject({ dayOfWeek: 'Monday', opens: '08:00' });
    const evil = jsonLdString({ name: '</script><script>alert(1)</script><!--' });
    expect(evil).not.toContain('</script>');
    expect(JSON.parse(evil).name).toBe('</script><script>alert(1)</script><!--');
  });
});
