import { ApiError, NetworkError } from '@rekebo/api-client';
import { expect, test } from 'vitest';
import { messageFor } from '@/features/auth/errors';
import { safeNext } from '@/lib/env';
import { relativeTime } from '@/lib/time';

test('safeNext only allows same-site relative paths', () => {
  expect(safeNext('/account/sessions')).toBe('/account/sessions');
  for (const bad of ['//evil.com', 'https://evil.com', '/\\evil.com', 'javascript:alert(1)', '', null, undefined]) {
    expect(safeNext(bad as string | null | undefined)).toBe('/account');
  }
  expect(safeNext('x', '/home')).toBe('/home');
});

test('relativeTime speaks the user language', () => {
  const now = new Date('2026-12-03T12:00:00Z');
  expect(relativeTime('2026-12-03T11:57:00Z', now, 'en')).toBe('3 minutes ago');
  expect(relativeTime('2026-12-03T09:00:00Z', now, 'fr')).toBe('il y a 3 heures');
  expect(relativeTime('2026-12-02T12:00:00Z', now, 'en')).toBe('yesterday');
  expect(relativeTime('2026-12-03T11:59:59Z', now, 'en')).toBe('1 second ago');
});

test('API problem codes map to translatable keys and never leak detail', () => {
  const e = (code: string, body = {}) => new ApiError(400, code, { code, detail: 'SECRET', ...body });
  expect(messageFor(e('otp.invalid', { attempts_remaining: 2 }))).toEqual({
    key: 'auth.errors.otpInvalid',
    values: { remaining: 2 },
  });
  expect(messageFor(e('otp.expired')).key).toBe('auth.errors.otpExpired');
  expect(messageFor(e('otp.ip_limited')).key).toBe('auth.errors.limited');
  expect(messageFor(e('otp.phone_limited')).key).toBe('auth.errors.limited');
  expect(messageFor(e('validation.failed', { errors: [{ field: 'phone', code: 'phone.invalid' }] })).key).toBe('auth.errors.phoneInvalid');
  expect(messageFor(e('validation.failed')).key).toBe('errors.validation.failed');
  expect(messageFor(new NetworkError()).key).toBe('auth.errors.network');
  expect(messageFor(new Error('boom')).key).toBe('errors.generic');
  expect(messageFor(e('something.new')).key).toBe('errors.generic');
});
