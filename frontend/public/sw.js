// Offline support (S28-03). Pages and API answers are never stored: they can hold personal data.
// Only the offline notice and Next's hashed, public build files are kept.
const CACHE = 'rekebo-v1';
const OFFLINE = '/offline.html';
const MAX_ASSETS = 80;

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.add(OFFLINE)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function asset(request) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response.ok) {
    await cache.put(request, response.clone());
    const stored = (await cache.keys()).filter((k) => new URL(k.url).pathname !== OFFLINE);
    await Promise.all(stored.slice(0, Math.max(0, stored.length - MAX_ASSETS)).map((k) => cache.delete(k)));
  }
  return response;
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE)));
  } else if (url.pathname.startsWith('/_next/static/')) {
    event.respondWith(asset(request));
  }
});
