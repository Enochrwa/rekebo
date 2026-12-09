export const shopUrl = (siteUrl: string, slug: string) => `${siteUrl.replace(/\/$/, '')}/${slug}`;
export const whatsappShare = (text: string) => `https://wa.me/?text=${encodeURIComponent(text)}`;
export const whatsappChat = (e164: string, text: string) =>
  `https://wa.me/${e164.replace(/\D/g, '')}?text=${encodeURIComponent(text)}`;
export const telHref = (e164: string) => `tel:${e164.replace(/[^+\d]/g, '')}`;
export const directionsUrl = (lat: number, lng: number) =>
  `https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}`;
