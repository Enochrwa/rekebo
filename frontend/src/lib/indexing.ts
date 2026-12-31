/** What search engines may crawl (S28-01). Exact and folder forms, so shop addresses that merely
 * begin with the same letters (`/meshack-repairs`) stay open. */
const PRIVATE = ['account', 'admin', 'agent', 'me', 'shop', 'fleet', 'login'];
const TOKENS = ['t', 's', 'w', 'q', 'p', 'devices', 'track', 'stop'];

export const DISALLOWED: string[] = [
  ...PRIVATE.flatMap((p) => [`/${p}$`, `/${p}/`]),
  ...TOKENS.map((p) => `/${p}/`),
  '/find?',
  '/request?',
];
