import type { components } from '@rekebo/api-client';
import type { Metadata } from 'next';
import { weekdayName } from '../shop/hours';

export type PublicBusiness = components['schemas']['PublicBusinessOut'];

function ogImage(b: PublicBusiness): { url: string; width: number; height: number } | null {
  const v = (m: PublicBusiness['cover']) => (m?.variants ?? {}) as Record<string, { url: string; width: number; height: number }>;
  return v(b.cover)['og'] ?? v(b.photos[0] ?? null)['og'] ?? v(b.logo)['sq256'] ?? null;
}

export function buildMetadata(b: PublicBusiness, siteUrl: string): Metadata {
  const url = `${siteUrl.replace(/\/$/, '')}/${b.slug}`;
  const services = b.categories.map((c) => c.name).join(', ');
  const description = (b.description?.trim() || services || b.name).slice(0, 200);
  const title = `${b.name} · ${b.area.name}`;
  const img = ogImage(b);
  return {
    title,
    description,
    alternates: { canonical: url },
    openGraph: {
      type: 'website', url, title, description, siteName: 'Rekebo',
      ...(img ? { images: [{ url: img.url, width: img.width, height: img.height, alt: b.name }] } : {}),
    },
    twitter: { card: img ? 'summary_large_image' : 'summary', title, description, ...(img ? { images: [img.url] } : {}) },
  };
}

/** schema.org LocalBusiness for search engines. */
export function buildJsonLd(b: PublicBusiness, siteUrl: string): Record<string, unknown> {
  const img = ogImage(b);
  return {
    '@context': 'https://schema.org',
    '@type': 'LocalBusiness',
    name: b.name,
    url: `${siteUrl.replace(/\/$/, '')}/${b.slug}`,
    ...(b.description ? { description: b.description } : {}),
    ...(b.contact_phone ? { telephone: b.contact_phone } : {}),
    ...(img ? { image: img.url } : {}),
    address: { '@type': 'PostalAddress', addressLocality: b.area.name, ...(b.area.parent_name ? { addressRegion: b.area.parent_name } : {}), addressCountry: 'RW' },
    ...(b.location ? { geo: { '@type': 'GeoCoordinates', latitude: b.location.lat, longitude: b.location.lng } } : {}),
    openingHoursSpecification: b.hours.map((h) => ({
      '@type': 'OpeningHoursSpecification', dayOfWeek: weekdayName(h.weekday, 'en'), opens: h.opens, closes: h.closes,
    })),
  };
}

/** Owner-controlled text goes inside a <script>: `</script>` and `<!--` must not survive. */
export function jsonLdString(data: Record<string, unknown>): string {
  return JSON.stringify(data).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
}
