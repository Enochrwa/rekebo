import { activeFilterCount, buildSearchQuery, emptyFilters, formatDistance, formatPrice, freshnessInfo, telUrl, whatsappDigits, whatsappUrl } from '../src/lib/search';
import { extractQrCode, isValidQrCode, normaliseQrCode } from '../src/lib/qr';

describe('buildSearchQuery', () => {
  test('defaults send only language, limit and relevance sort', () => {
    expect(buildSearchQuery(emptyFilters, 'en')).toEqual({ lang: 'en', limit: 20, sort: 'relevance' });
  });

  test('trims the text, maps filters to API names and rounds coordinates', () => {
    const q = buildSearchQuery(
      { q: '  screen   repair ', districtId: 'd1', categoryId: 'c1', minTier: 'verified', sort: 'distance', coords: { lat: -1.944_412_3, lng: 30.061_998_7 } },
      'fr',
      'CUR',
      10,
    );
    expect(q).toEqual({ lang: 'fr', limit: 10, q: 'screen repair', district: 'd1', category: ['c1'], min_tier: 'verified', lat: -1.9444, lng: 30.062, sort: 'distance', cursor: 'CUR' });
  });

  test('distance sort without a position falls back to relevance', () => {
    expect(buildSearchQuery({ ...emptyFilters, sort: 'distance' }, 'rw').sort).toBe('relevance');
  });

  test('query text is capped at 80 characters and blank text is omitted', () => {
    expect(buildSearchQuery({ ...emptyFilters, q: 'x'.repeat(200) }, 'en').q).toHaveLength(80);
    expect(buildSearchQuery({ ...emptyFilters, q: '   ' }, 'en')).not.toHaveProperty('q');
  });

  test('counts active filters', () => {
    expect(activeFilterCount(emptyFilters)).toBe(0);
    expect(activeFilterCount({ ...emptyFilters, districtId: 'd', minTier: 'basic', coords: { lat: 0, lng: 0 } })).toBe(3);
  });
});

describe('formatting', () => {
  test('distance', () => {
    expect(formatDistance(null)).toBeNull();
    expect(formatDistance(40)).toBe('< 100 m');
    expect(formatDistance(847)).toBe('850 m');
    expect(formatDistance(1234)).toBe('1.2 km');
    expect(formatDistance(1234, 'fr')).toBe('1,2 km');
    expect(formatDistance(14_600)).toBe('15 km');
  });

  test('price', () => {
    expect(formatPrice(null, null)).toBeNull();
    expect(formatPrice(5000, null)).toBe('5,000 RWF');
    expect(formatPrice(5000, 5000)).toBe('5,000 RWF');
    expect(formatPrice(5000, 12_500)).toBe('5,000–12,500 RWF');
    expect(formatPrice(5000, 8000, 'RWF', 'fr')).toBe('5 000–8 000 RWF');
  });

  test('freshness carries level, key and a relative age', () => {
    const now = new Date('2026-12-10T12:00:00Z');
    const f = freshnessInfo('ok', '2026-12-07T12:00:00Z', now, 'en');
    expect(f).toMatchObject({ level: 'ok', key: 'mobile.freshness.ok' });
    expect(f.ago).toBe('3 days ago');
    expect(freshnessInfo('stale', null, now, 'en').ago).toBeNull();
  });
});

describe('contact links', () => {
  test('local and international numbers become wa.me / tel links', () => {
    expect(whatsappDigits('0788 123 456')).toBe('250788123456');
    expect(whatsappDigits('+250 788 123 456')).toBe('250788123456');
    expect(whatsappUrl('0788123456', 'Hi there')).toBe('https://wa.me/250788123456?text=Hi%20there');
    expect(telUrl('0788123456')).toBe('tel:+250788123456');
  });
  test('junk yields no link', () => {
    expect(whatsappUrl('abc')).toBeNull();
    expect(telUrl(null)).toBeNull();
  });
});

describe('qr codes', () => {
  test('normalises case, separators and look-alikes', () => {
    expect(normaliseQrCode('k7m2-q9xa')).toBe('K7M2Q9XA');
    expect(normaliseQrCode('oi1l 0000')).toBe('01110000');
  });
  test('validates exactly 8 Crockford characters', () => {
    expect(isValidQrCode('K7M2Q9XA')).toBe(true);
    expect(isValidQrCode('K7M2Q9X')).toBe(false);
    expect(isValidQrCode('K7M2Q9XAB')).toBe(false);
    expect(isValidQrCode('K7M2Q9XU')).toBe(false);
  });
  test('extracts the code from a scanned link or bare text', () => {
    expect(extractQrCode('https://rekebo.com/q/K7M2Q9XA')).toBe('K7M2Q9XA');
    expect(extractQrCode('k7m2q9xa')).toBe('K7M2Q9XA');
    expect(extractQrCode('https://example.com/nothing')).toBeNull();
  });
});
