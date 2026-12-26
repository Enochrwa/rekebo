/** 200 basis points reads as "2%". */
export const rate = (bps: number): string => `${bps / 100}%`;

/** What would be kept from `amount`, rounded down like the server does. */
export const cut = (amount: number, bps: number): number => Math.floor((amount * bps) / 10_000);

/** 'YYYY-MM' in Kigali (UTC+2), `back` months before the current one. */
export const month = (back = 0, now: Date = new Date()): string => {
  const k = new Date(now.getTime() + 2 * 3_600_000);
  return new Date(Date.UTC(k.getUTCFullYear(), k.getUTCMonth() - back, 1)).toISOString().slice(0, 7);
};
