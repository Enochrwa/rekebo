import { z } from 'zod';
import reservedSlugs from './reserved-slugs.json' with { type: 'json' };

/** Normalise Rwandan and international phone input to E.164; returns null if not plausible. */
export function normalisePhone(input: string, defaultCountryCode = '250'): string | null {
  const digits = input.replace(/[\s().-]/g, '');
  let e164: string;
  if (digits.startsWith('+')) e164 = digits;
  else if (digits.startsWith('00')) e164 = `+${digits.slice(2)}`;
  else if (digits.startsWith('0')) e164 = `+${defaultCountryCode}${digits.slice(1)}`;
  else if (digits.startsWith(defaultCountryCode)) e164 = `+${digits}`;
  else return null;
  return /^\+[1-9]\d{7,14}$/.test(e164) ? e164 : null;
}

export const phoneSchema = z
  .string()
  .transform((v, ctx) => {
    const n = normalisePhone(v);
    if (!n) ctx.addIssue({ code: 'custom', message: 'phone.invalid' });
    return n ?? z.NEVER;
  });

export const RESERVED_SLUGS: ReadonlySet<string> = new Set(reservedSlugs);

/** 3–32 chars, [a-z0-9-], no leading/trailing/double hyphen, not reserved (ADR-0009). */
export const slugSchema = z
  .string()
  .transform((s) => s.trim().toLowerCase())
  .pipe(
    z
      .string()
      .min(3, 'slug.too_short')
      .max(32, 'slug.too_long')
      .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, 'slug.invalid')
      .refine((s) => !RESERVED_SLUGS.has(s), 'slug.reserved'),
  );

/** Money: whole currency units + ISO 4217 code (ADR-0010). No floats. */
export const moneySchema = z.object({
  amount: z.number().int().nonnegative(),
  currency: z.string().length(3).regex(/^[A-Z]{3}$/),
});
export type Money = z.infer<typeof moneySchema>;

export const publicCodeSchema = z.string().regex(/^[0-9A-HJKMNP-TV-Z]{12}$/, 'public_code.invalid');

/** Luhn check for 15-digit IMEIs. */
export function isValidImei(imei: string): boolean {
  if (!/^\d{15}$/.test(imei)) return false;
  let sum = 0;
  for (let i = 0; i < 15; i++) {
    let d = Number(imei[14 - i]);
    if (i % 2 === 1) {
      d *= 2;
      if (d > 9) d -= 9;
    }
    sum += d;
  }
  return sum % 10 === 0;
}

/** Six digits; tolerates the spaces/hyphens people paste from SMS ("123 456"). */
export function normaliseOtpCode(input: string): string | null {
  const digits = input.replace(/[\s-]/g, '');
  return /^\d{6}$/.test(digits) ? digits : null;
}

export const otpCodeSchema = z.string().transform((v, ctx) => {
  const n = normaliseOtpCode(v);
  if (!n) ctx.addIssue({ code: 'custom', message: 'otp.format' });
  return n ?? z.NEVER;
});
export * from './model-profile.ts';

export * from './price-list.ts';
export * from './grading.ts';
export * from './tradein.ts';
export * from './fleet.ts';
export * from './cheki.ts';
export * from './voice.ts';
