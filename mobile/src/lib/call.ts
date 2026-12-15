import { ApiError, NetworkError, messageFor, unwrap, type MessageRef } from '@rekebo/api-client';

/**
 * Run an openapi-fetch call and return its data. A rejected fetch (no signal, DNS, timeout) becomes a
 * `NetworkError` so screens can offer "try again" instead of a generic failure.
 */
export async function call<T>(request: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  let result;
  try {
    result = await request;
  } catch (e) {
    if (e instanceof ApiError || e instanceof NetworkError) throw e;
    throw new NetworkError(e);
  }
  return unwrap(result);
}

/** Problem codes (item/catalogue/verification/claims/agent) → i18n key. The server `detail` is never shown. */
const CODE_KEYS: Record<string, string> = {
  'entitlement.limit_reached': 'mobile.errors.planLimit',
  'business.limit_reached': 'mobile.errors.shopLimit',
  'agent.daily_limit': 'mobile.errors.agentDailyLimit',
  'item.archived': 'mobile.errors.itemArchived',
  'item.not_found': 'mobile.errors.notFound',
  'business.not_found': 'mobile.errors.notFound',
  'template.not_found': 'mobile.errors.notFound',
  'qr_kit.not_found': 'mobile.errors.qrNotFound',
  'qr_kit.not_available': 'mobile.errors.qrNotAvailable',
  'qr_kit.in_use': 'mobile.errors.qrNotAvailable',
  'qr_kit.voided': 'mobile.errors.qrNotFound',
  'claim.expired': 'mobile.errors.claimExpired',
  'claim.not_found': 'mobile.errors.claimGone',
  'verification.request_open': 'mobile.errors.requestOpen',
  'verification.already_verified': 'mobile.errors.alreadyVerified',
  'verification.profile_incomplete': 'mobile.errors.profileIncomplete',
  'verification.evidence_required': 'mobile.errors.evidenceRequired',
  'verification.not_open': 'mobile.errors.requestClosed',
  'business.role_required': 'mobile.errors.roleRequired',
  'quote.not_found': 'problems.quote.not_found',
  'quote.not_editable': 'problems.quote.not_editable',
  'quote.not_open': 'problems.quote.not_open',
  'quote.expired': 'problems.quote.expired',
  'quote.withdrawn': 'problems.quote.withdrawn',
  'quote.superseded': 'problems.quote.superseded',
  'quote.declined': 'problems.quote.declined',
  'quote.not_chosen': 'problems.quote.not_chosen',
  'quote.already_approved': 'problems.quote.already_approved',
  'quote.request_closed': 'problems.quote.request_closed',
  'quote.request_already_approved': 'problems.quote.request_already_approved',
  'quote.draft_exists': 'problems.quote.draft_exists',
  'quote.total_required': 'problems.quote.total_required',
  'quote.total_too_large': 'problems.quote.total_too_large',
  'quote.line_item_invalid': 'problems.quote.line_item_invalid',
  'quote.shop_inactive': 'problems.quote.shop_inactive',
  'precondition.required': 'problems.precondition.required',
  'precondition.failed': 'problems.precondition.failed',
  'request.has_approved_quote': 'problems.request.has_approved_quote',
  'request.walk_in_daily_limit': 'problems.request.walk_in_daily_limit',
  'idempotency.in_progress': 'mobile.errors.inProgress',
  'pagination.invalid_cursor': 'mobile.errors.staleList',
};

/** Field-level codes returned inside `validation.failed`. */
const FIELD_KEYS: Record<string, string> = {
  'price.min_required': 'mobile.errors.fields.priceMinRequired',
  'price.max_below_min': 'mobile.errors.fields.priceMaxBelowMin',
  'item.grade_not_for_service': 'mobile.errors.fields.gradeNotForService',
  'item.stock_not_for_service': 'mobile.errors.fields.stockNotForService',
  'item.attributes_invalid': 'mobile.errors.fields.attributesInvalid',
  'template.title_too_short': 'mobile.errors.fields.titleTooShort',
  'field.required': 'mobile.errors.fields.required',
  'field.invalid_option': 'mobile.errors.fields.invalidOption',
  'field.too_long': 'mobile.errors.fields.tooLong',
  'field.unknown': 'mobile.errors.fields.unknown',
  'phone.invalid': 'mobile.errors.fields.phoneInvalid',
  'category.invalid': 'mobile.errors.fields.categoryInvalid',
  'location.out_of_country': 'mobile.errors.fields.outOfCountry',
  'location.area_mismatch': 'mobile.errors.fields.areaMismatch',
  'slug.format': 'mobile.errors.fields.slug',
  'slug.length': 'mobile.errors.fields.slug',
  'slug.numeric': 'mobile.errors.fields.slug',
  'slug.reserved': 'mobile.errors.fields.slugTaken',
  'slug.taken': 'mobile.errors.fields.slugTaken',
  'shop.photos_max': 'mobile.errors.planLimit',
  'shop.categories_max': 'mobile.errors.planLimit',
  'premises.too_far': 'mobile.premises.failures.tooFar',
  'premises.photos_missing': 'mobile.premises.failures.photosMissing',
  'premises.consent_missing': 'mobile.premises.failures.consentMissing',
  'premises.checklist_failed': 'mobile.premises.failures.checklistFailed',
  'premises.checklist_incomplete': 'mobile.premises.failures.checklistIncomplete',
  'premises.no_pin': 'mobile.premises.failures.noPin',
  'media.wrong_purpose': 'mobile.errors.photoRejected',
};

/** Translate any thrown error into one or more i18n refs (validation problems can carry several). */
export function friendlyErrors(error: unknown): MessageRef[] {
  if (error instanceof NetworkError) return [{ key: 'mobile.errors.network' }];
  if (error instanceof ApiError) {
    const byCode = CODE_KEYS[error.code];
    if (byCode) return [{ key: byCode, ...limitValues(error) }];
    if (error.code === 'validation.failed') {
      const keys = [...new Set(error.fieldErrors.map((e) => FIELD_KEYS[e.code]).filter((k): k is string => !!k))];
      if (keys.length) return keys.map((key) => ({ key }));
    }
    if (error.status === 403) return [{ key: 'mobile.errors.forbidden' }];
    if (error.status === 404) return [{ key: 'mobile.errors.notFound' }];
    if (error.status === 429) return [{ key: 'mobile.errors.tooMany' }];
    if (error.status >= 500) return [{ key: 'mobile.errors.server' }];
  }
  return [messageFor(error)];
}

function limitValues(e: ApiError): { values?: Record<string, number> } {
  const limit = Number(e.body['limit']);
  return Number.isFinite(limit) && e.code === 'entitlement.limit_reached' ? { values: { limit } } : {};
}

export const friendlyError = (error: unknown): MessageRef => friendlyErrors(error)[0]!;

export const isNetworkError = (e: unknown): boolean => e instanceof NetworkError;
