/** Numeric `major.minor.patch` comparison; pre-release/build suffixes are ignored and missing parts count as 0. */
export function parseVersion(v: string): [number, number, number] {
  const core = v.trim().replace(/^v/i, '').split(/[-+]/)[0] ?? '';
  const [a = '0', b = '0', c = '0'] = core.split('.');
  const n = (s: string): number => {
    const x = Number.parseInt(s, 10);
    return Number.isFinite(x) && x >= 0 ? x : 0;
  };
  return [n(a), n(b), n(c)];
}

/** -1 when `a` is older than `b`, 0 when equal, 1 when newer. */
export function compareVersions(a: string, b: string): -1 | 0 | 1 {
  const x = parseVersion(a);
  const y = parseVersion(b);
  for (let i = 0; i < 3; i++) {
    if (x[i]! < y[i]!) return -1;
    if (x[i]! > y[i]!) return 1;
  }
  return 0;
}

export const isOlder = (current: string, minimum: string | null | undefined): boolean =>
  !!minimum && compareVersions(current, minimum) < 0;
