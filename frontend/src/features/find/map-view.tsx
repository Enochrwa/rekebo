'use client';

// This module is only ever loaded through `React.lazy(() => import('./map-view'))`, i.e. when the
// person opens the map. maplibre-gl (~200 KB) is therefore never part of the list's bundle.
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useEffect, useRef } from 'react';
import type { SearchShop } from './result-card';

export interface MapViewProps {
  shops: SearchShop[];
  me: { lat: number; lng: number } | null;
  label: string;
}

const KIGALI: [number, number] = [30.0619, -1.9441];

/** Raster basemap by default; set NEXT_PUBLIC_MAP_STYLE_URL to a vector style when one is paid for. */
function style(): string | maplibregl.StyleSpecification {
  const url = process.env.NEXT_PUBLIC_MAP_STYLE_URL;
  if (url) return url;
  return {
    version: 8,
    sources: {
      osm: {
        type: 'raster',
        tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
        tileSize: 256,
        maxzoom: 19,
        attribution: '© OpenStreetMap contributors',
      },
    },
    layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
  };
}

export default function MapView({ shops, me, label }: MapViewProps) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const markers = useRef<maplibregl.Marker[]>([]);

  useEffect(() => {
    if (!el.current) return;
    const m = new maplibregl.Map({ container: el.current, style: style(), center: KIGALI, zoom: 11, attributionControl: { compact: true } });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    map.current = m;
    return () => {
      markers.current.forEach((k) => k.remove());
      m.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    markers.current.forEach((k) => k.remove());
    markers.current = [];
    const bounds = new maplibregl.LngLatBounds();
    for (const s of shops) {
      if (!s.location) continue;
      const a = document.createElement('a');
      a.href = `/${s.slug}`;
      a.title = s.name;
      a.setAttribute('aria-label', s.name);
      a.className = 'block size-6 rounded-full border-2 border-white bg-teal-600 shadow';
      const popup = new maplibregl.Popup({ offset: 14, closeButton: false }).setText(s.name);
      markers.current.push(new maplibregl.Marker({ element: a }).setLngLat([s.location.lng, s.location.lat]).setPopup(popup).addTo(m));
      bounds.extend([s.location.lng, s.location.lat]);
    }
    if (me) bounds.extend([me.lng, me.lat]);
    if (!bounds.isEmpty()) m.fitBounds(bounds, { padding: 48, maxZoom: 15, duration: 0 });
  }, [shops, me]);

  return <div ref={el} role="region" aria-label={label} className="h-72 w-full overflow-hidden rounded-lg border border-gray-200 bg-gray-100 sm:h-96" />;
}
