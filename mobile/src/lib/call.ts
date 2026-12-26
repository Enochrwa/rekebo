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
  'business.not_active': 'problems.business.not_active',
  'listing.not_found': 'problems.listing.not_found',
  'listing.grade_too_high': 'problems.listing.grade_too_high',
  'listing.defects_required': 'problems.listing.defects_required',
  'listing.photos_required': 'problems.listing.photos_required',
  'listing.too_many_photos': 'problems.listing.too_many_photos',
  'listing.category_invalid': 'problems.listing.category_invalid',
  'listing.device_already_listed': 'problems.listing.device_already_listed',
  'listing.device_moved': 'problems.listing.device_moved',
  'listing.transfer_pending': 'problems.listing.transfer_pending',
  'listing.seller_must_hold': 'problems.listing.seller_must_hold',
  'listing.wrong_state': 'problems.listing.wrong_state',
  'listing.limit_reached': 'problems.listing.limit_reached',
  'listing.verification_required': 'problems.listing.verification_required',
  'listing.already_reported': 'problems.listing.already_reported',
  'listing.own': 'problems.listing.own',
  'listing.sale_already_verified': 'problems.listing.sale_already_verified',
  'partorder.no_suppliers': 'problems.partorder.no_suppliers',
  'partorder.too_many_suppliers': 'problems.partorder.too_many_suppliers',
  'partorder.limit_reached': 'problems.partorder.limit_reached',
  'partorder.daily_limit': 'problems.partorder.daily_limit',
  'partorder.not_found': 'problems.partorder.not_found',
  'partorder.wrong_state': 'problems.partorder.wrong_state',
  'partorder.hold_lapsed': 'problems.partorder.hold_lapsed',
  'partorder.supplier_unavailable': 'problems.partorder.supplier_unavailable',
  'partorder.not_enough_stock': 'problems.partorder.not_enough_stock',
  'partorder.offer_invalid': 'problems.partorder.offer_invalid',
  'partorder.reason_invalid': 'problems.partorder.reason_invalid',
  'supplier.not_registered': 'problems.supplier.not_registered',
  'supplier.phone_required': 'problems.supplier.phone_required',
  'supplier.reason_required': 'problems.supplier.reason_required',
  'supplier.wrong_state': 'problems.supplier.wrong_state',
  'supplier.not_found': 'problems.supplier.not_found',
  'supplier.not_approved': 'problems.supplier.not_approved',
  'parts.category_invalid': 'problems.parts.category_invalid',
  'parts.too_many_models': 'problems.parts.too_many_models',
  'parts.limit_reached': 'problems.parts.limit_reached',
  'parts.sku_taken': 'problems.parts.sku_taken',
  'parts.not_found': 'problems.parts.not_found',
  'parts.import_too_big': 'problems.parts.import_too_big',
  'parts.search_needs_target': 'problems.parts.search_needs_target',
  'parts.search_limit': 'problems.parts.search_limit',
  'billing.plan_not_found': 'problems.billing.plan_not_found',
  'billing.plan_unavailable': 'problems.billing.plan_unavailable',
  'billing.invoice_open': 'problems.billing.invoice_open',
  'billing.invoice_not_found': 'problems.billing.invoice_not_found',
  'billing.months_invalid': 'problems.billing.months_invalid',
  'billing.invoice_state': 'problems.billing.invoice_state',
  'billing.txn_invalid': 'problems.billing.txn_invalid',
  'billing.txn_used': 'problems.billing.txn_used',
  'billing.amount_mismatch': 'problems.billing.amount_mismatch',
  'billing.proof_not_met': 'problems.billing.proof_not_met',
  'billing.no_subscription': 'problems.billing.no_subscription',
  'billing.own_shop': 'problems.billing.own_shop',
  'payment.unavailable': 'problems.payment.unavailable',
  'payment.phone_invalid': 'problems.payment.phone_invalid',
  'payment.in_progress': 'problems.payment.in_progress',
  'payment.limit_reached': 'problems.payment.limit_reached',
  'payment.not_found': 'problems.payment.not_found',
  'payment.not_in_review': 'problems.payment.not_in_review',
  'payment.cannot_apply': 'problems.payment.cannot_apply',
  'payment.refund_ref_required': 'problems.payment.refund_ref_required',
  'payment.refund_in_progress': 'problems.payment.refund_in_progress',
  'payment.cannot_refund': 'problems.payment.cannot_refund',
  'transfer.not_found': 'problems.transfer.not_found',
  'deposit.unavailable': 'problems.deposit.unavailable',
  'deposit.not_found': 'problems.deposit.not_found',
  'deposit.over_limit': 'problems.deposit.over_limit',
  'deposit.state': 'problems.deposit.state',
  'deposit.not_enough_held': 'problems.deposit.not_enough_held',
  'deposit.disputed': 'problems.deposit.disputed',
  'deposit.nothing_to_settle': 'problems.deposit.nothing_to_settle',
  'commission.terms_required': 'problems.commission.terms_required',
  'commission.off': 'problems.commission.off',
  'commission.terms_changed': 'problems.commission.terms_changed',
  'commission.not_challengeable': 'problems.commission.not_challengeable',
  'commission.already_decided': 'problems.commission.already_decided',
  'commission.nothing_owed': 'problems.commission.nothing_owed',
  'commission.reference_used': 'problems.commission.reference_used',
  'commission.review_not_found': 'problems.commission.review_not_found',
  'report.month_invalid': 'problems.report.month_invalid',
  'reconciliation.period_invalid': 'problems.reconciliation.period_invalid',
  'reconciliation.file_invalid': 'problems.reconciliation.file_invalid',
  'reconciliation.not_found': 'problems.reconciliation.not_found',
  'reconciliation.already_resolved': 'problems.reconciliation.already_resolved',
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
  'ticket.not_found': 'problems.ticket.not_found',
  'ticket.invalid_transition': 'problems.ticket.invalid_transition',
  'ticket.cancel_reason_required': 'problems.ticket.cancel_reason_required',
  'ticket.cancel_reason_unexpected': 'problems.ticket.cancel_reason_unexpected',
  'ticket.evidence_required': 'problems.ticket.evidence_required',
  'ticket.final': 'problems.ticket.final',
  'ticket.not_ready': 'problems.ticket.not_ready',
  'ticket.cancel_not_allowed': 'problems.ticket.cancel_not_allowed',
  'ticket.card_not_available': 'problems.ticket.card_not_available',
  'ticket.invalid_stage': 'problems.ticket.invalid_stage',
  'ticket.invalid_photos': 'problems.ticket.invalid_photos',
  'ticket.photo_already_attached': 'problems.ticket.photo_already_attached',
  'ticket.too_many_photos_stage': 'problems.ticket.too_many_photos_stage',
  'ticket.too_many_photos': 'problems.ticket.too_many_photos',
  'ticket.photo_not_found': 'problems.ticket.photo_not_found',
  'ticket.precondition': 'problems.ticket.precondition',
  'review.not_collected': 'problems.review.not_collected',
  'review.window_closed': 'problems.review.window_closed',
  'review.no_evidence': 'problems.review.no_evidence',
  'review.already_exists': 'problems.review.already_exists',
  'review.not_found': 'problems.review.not_found',
  'review.hidden': 'problems.review.hidden',
  'review.already_replied': 'problems.review.already_replied',
  'review.invalid_reason': 'problems.review.invalid_reason',
  'report.invalid': 'problems.report.invalid',
  'report.already_sent': 'problems.report.already_sent',
  'report.not_found': 'problems.report.not_found',
  'report.already_handled': 'problems.report.already_handled',
  'report.not_a_review': 'problems.report.not_a_review',
  'report.invalid_action': 'problems.report.invalid_action',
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
  'conversation.closed': 'problems.conversation.closed',
  'conversation.you_blocked': 'problems.conversation.you_blocked',
  'conversation.closed_to_you': 'problems.conversation.closed_to_you',
  'conversation.slow_down': 'problems.conversation.slow_down',
  'conversation.daily_limit': 'problems.conversation.daily_limit',
  'conversation.wait_for_reply': 'problems.conversation.wait_for_reply',
  'conversation.quick_reply_unknown': 'problems.conversation.quick_reply_unknown',
  'conversation.empty': 'problems.conversation.empty',
  'conversation.saved_replies_full': 'problems.conversation.saved_replies_full',
  'conversation.saved_reply_not_found': 'problems.conversation.saved_reply_not_found',
  'conversation.not_found': 'problems.conversation.not_found',
  'conversation.message_not_found': 'problems.conversation.message_not_found',
  'report.own_message': 'problems.report.own_message',
  'report.not_a_message': 'problems.report.not_a_message',
  'media.not_usable': 'problems.media.not_usable',
  'mfa.code_invalid': 'problems.mfa.code_invalid',
  'mfa.locked': 'problems.mfa.locked',
  'mfa.already_enrolled': 'problems.mfa.already_enrolled',
  'mfa.not_enrolled': 'problems.mfa.not_enrolled',
  'mfa.not_started': 'problems.mfa.not_started',
  'mfa.required_for_role': 'problems.mfa.required_for_role',
  'mfa.cannot_reset_self': 'problems.mfa.cannot_reset_self',
  'mfa.step_up_required': 'problems.mfa.step_up_required',
  'mfa.enrolment_required': 'problems.mfa.enrolment_required',
  'mfa.one_code_required': 'problems.mfa.one_code_required',
  'health.answers_invalid': 'problems.health.answers_invalid',
  'reminder.not_found': 'problems.reminder.not_found',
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

/** The server says what the person was looking at is out of date (412), or sent no version (428). */
export const isConflict = (e: unknown): boolean => e instanceof ApiError && (e.status === 412 || e.code === 'precondition.failed');

export const isNetworkError = (e: unknown): boolean => e instanceof NetworkError;
