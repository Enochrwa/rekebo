import type { MetadataRoute } from 'next';

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: 'Rekebo',
    short_name: 'Rekebo',
    description: 'Fix it. Prove it. Renew it.',
    start_url: '/',
    display: 'standalone',
    background_color: '#FFFFFF',
    theme_color: '#0F5C63',
    icons: [],
  };
}
