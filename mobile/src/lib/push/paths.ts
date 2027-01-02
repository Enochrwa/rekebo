/**
 * A push payload carries `data.path`, a route inside this app. It comes from our server, but a
 * notification is still input: only routes the app knows are opened, everything else is ignored.
 */
const ID = '[A-Za-z0-9_-]{1,64}';
const ALLOWED: readonly RegExp[] = [
  /^\/notices$/,
  /^\/community$/,
  /^\/stories$/,
  new RegExp(`^/stories/${ID}$`),
  /^\/repairs$/,
  /^\/requests$/,
  /^\/requests\/[A-Za-z0-9_-]{1,64}$/,
  /^\/messages$/,
  /^\/messages\/[A-Za-z0-9_-]{1,64}$/,
  /^\/devices$/,
  /^\/devices\/[A-Za-z0-9_-]{1,64}$/,
  /^\/dispute$/,
  /^\/technician$/,
  /^\/privacy$/,
  /^\/market$/,
  /^\/arrivals$/,
  new RegExp(`^/arrivals/${ID}$`),
  /^\/agent\/earnings$/,
  /^\/cheki$/,
  /^\/cheki\/inspector$/,
  new RegExp(`^/cheki/${ID}$`),
  /^\/fleet$/,
  new RegExp(`^/fleet/${ID}$`),
  new RegExp(`^/fleet/${ID}/requests/${ID}$`),
  new RegExp(`^/biz/${ID}/fleet$`),
  new RegExp(`^/biz/${ID}/fleet/${ID}$`),
  /^\/trade-ins$/,
  /^\/trade-ins\/[A-Za-z0-9_-]{1,64}$/,
  /^\/market\/[A-Za-z0-9_-]{1,64}$/,
  new RegExp(`^/biz/${ID}/(requests|repairs|repair|quotes|messages|disputes|dispute|summary|devices|team|reviews|billing|parts|supplier|part-orders|part-asks|payouts|sell|trade-ins|community)$`),
  new RegExp(`^/biz/${ID}/requests/${ID}$`),
  new RegExp(`^/biz/${ID}/messages/${ID}$`),
];
const QUERY = /^[A-Za-z0-9_.=&%-]{0,200}$/;

/** The path to open, or null when the value is not an allowed in-app route. */
export function safePath(value: unknown): string | null {
  if (typeof value !== 'string' || value.length === 0 || value.length > 300) return null;
  if (!value.startsWith('/') || value.startsWith('//') || value.includes('\\')) return null;
  const [path = '', query, ...rest] = value.split('?');
  if (rest.length > 0 || path.includes('..') || (query !== undefined && !QUERY.test(query))) return null;
  return ALLOWED.some((re) => re.test(path)) ? value : null;
}

/** Reads `data.path` from a notification's data bag. */
export function pathFromData(data: unknown): string | null {
  if (!data || typeof data !== 'object') return null;
  return safePath((data as Record<string, unknown>)['path']);
}
