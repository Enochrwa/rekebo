/** API problem code → i18n key. Shared by web and mobile so both speak the same errors. */
import { ApiError, NetworkError } from './auth.ts';

export interface MessageRef {
  key: string;
  values?: Record<string, string | number>;
}

/** Map API problem codes to i18n keys. The server `detail` is never shown (api-design §1). */
export function messageFor(error: unknown): MessageRef {
  if (error instanceof NetworkError) return { key: 'auth.errors.network' };
  if (!(error instanceof ApiError)) return { key: 'errors.generic' };
  switch (error.code) {
    case 'otp.invalid':
      return {
        key: 'auth.errors.otpInvalid',
        values: { remaining: Number(error.body['attempts_remaining'] ?? 0) },
      };
    case 'otp.expired':
      return { key: 'auth.errors.otpExpired' };
    case 'otp.too_soon':
      return { key: 'auth.errors.tooSoon' };
    case 'otp.phone_limited':
    case 'otp.ip_limited':
      return { key: 'auth.errors.limited' };
    case 'otp.budget_exhausted':
      return { key: 'auth.errors.budget' };
    case 'otp.delivery_failed':
      return { key: 'auth.errors.deliveryFailed' };
    case 'consent.required':
      return { key: 'auth.errors.consentRequired' };
    case 'consent.version_stale':
      return { key: 'consent.staleVersion' };
    case 'auth.account_unavailable':
      return { key: 'auth.errors.accountUnavailable' };
    case 'validation.failed':
      return error.fieldErrors.some((e) => e.field === 'phone')
        ? { key: 'auth.errors.phoneInvalid' }
        : { key: 'errors.validation.failed' };
    default:
      return { key: 'errors.generic' };
  }
}
