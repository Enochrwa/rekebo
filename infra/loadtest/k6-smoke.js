// Staging load smoke (S6-08). Read-heavy public paths plus one authenticated shop dashboard.
//   k6 run -e BASE_URL=https://staging-api.example.rw/v1 infra/loadtest/k6-smoke.js
//   k6 run -e BASE_URL=... -e SHOP_TOKEN=<access token> -e SHOP_ID=<uuid> infra/loadtest/k6-smoke.js
// Thresholds mirror the plan's budgets (docs/architecture/non-functional): p95 < 800 ms on a 3G
// profile's server share, error rate < 1 %. A failed threshold exits non-zero, so CI can gate on it.
import http from 'k6/http';
import { check, group, sleep } from 'k6';

const BASE = __ENV.BASE_URL || 'http://localhost:8000/v1';
const TOKEN = __ENV.SHOP_TOKEN;
const SHOP = __ENV.SHOP_ID;

export const options = {
  scenarios: {
    browse: { executor: 'ramping-vus', startVUs: 0, stages: [
      { duration: '30s', target: 20 }, { duration: '2m', target: 50 }, { duration: '30s', target: 0 },
    ], exec: 'browse' },
    shop: { executor: 'constant-vus', vus: 5, duration: '3m', exec: 'shop', startTime: '10s' },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{group:::browse}': ['p(95)<800'],
    'http_req_duration{group:::shop}': ['p(95)<800'],
  },
};

export function browse() {
  group('browse', () => {
    check(http.get(`${BASE}/health`), { 'health 200': (r) => r.status === 200 });
    check(http.get(`${BASE}/categories?lang=en`), { 'categories 200': (r) => r.status === 200 });
    check(http.get(`${BASE}/admin-areas?level=district&lang=en`), { 'areas 200': (r) => r.status === 200 });
    // an unknown warranty code must be a cheap, uniform 404 (no enumeration signal, no 500)
    check(http.get(`${BASE}/public/warranty/0000000000ZZ`), { 'warranty 404': (r) => r.status === 404 });
  });
  sleep(1);
}

export function shop() {
  if (!TOKEN || !SHOP) return;
  const headers = { Authorization: `Bearer ${TOKEN}` };
  group('shop', () => {
    check(http.get(`${BASE}/businesses/${SHOP}/dashboard`, { headers }), { 'dashboard 200': (r) => r.status === 200 });
    check(http.get(`${BASE}/businesses/${SHOP}/tickets?filter=active`, { headers }), { 'tickets 200': (r) => r.status === 200 });
    check(http.get(`${BASE}/businesses/${SHOP}/quotes`, { headers }), { 'quotes 200': (r) => r.status === 200 });
  });
  sleep(2);
}
