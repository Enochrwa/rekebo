import { z } from 'zod';

import { normaliseOtpCode, normalisePhone, RESERVED_SLUGS } from './index.ts';

export const phoneSchema = z.string().transform((v, ctx) => {
  const n = normalisePhone(v);
  if (!n) ctx.addIssue({ code: 'custom', message: 'phone.invalid' });
  return n ?? z.NEVER;
});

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

export const otpCodeSchema = z.string().transform((v, ctx) => {
  const n = normaliseOtpCode(v);
  if (!n) ctx.addIssue({ code: 'custom', message: 'otp.format' });
  return n ?? z.NEVER;
});
