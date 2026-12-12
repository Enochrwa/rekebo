/** Kit codes are 8 Crockford base-32 characters (no I, L, O, U): easy to read off a sticker. */
const CODE = /^[0-9A-HJKMNP-TV-Z]{8}$/;

/** Forgive typing habits: case, spaces, dashes, and Crockford look-alikes (O→0, I/L→1). */
export function normaliseQrCode(input: string): string {
  return input.toUpperCase().replace(/[\s-]/g, '').replace(/O/g, '0').replace(/[IL]/g, '1');
}

export const isValidQrCode = (input: string): boolean => CODE.test(normaliseQrCode(input));

/** A scanned QR holds either the bare code or a link ending in it (…/q/ABCD2345). Returns null when neither. */
export function extractQrCode(scanned: string): string | null {
  const text = scanned.trim();
  const candidates = [text, ...text.split(/[/?#=&]/).reverse()];
  for (const c of candidates) {
    const n = normaliseQrCode(c);
    if (CODE.test(n)) return n;
  }
  return null;
}
