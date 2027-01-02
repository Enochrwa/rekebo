import { ApiError, messageFor, type MessageRef } from '@rekebo/api-client';

/** Problem codes that have friendly copy under `problems.<code>` (dots are nesting). */
export const KNOWN_PROBLEMS: ReadonlySet<string> = new Set([
  'community.disabled', 'community.story_not_found', 'community.story_exists', 'community.story_not_waiting', 'community.consent_outdated', 'community.personal_data', 'community.verification_required', 'community.repair_not_finished', 'community.customer_has_no_account', 'community.pick_two_photos', 'community.subject_not_found', 'community.question_not_found', 'community.cannot_ask', 'community.daily_limit', 'community.answer_hidden', 'community.cannot_block_self', 'community.save_the_arrival', 'community.reason_required',
  'arrivals.disabled', 'arrivals.not_found', 'arrivals.time_needs_zone', 'arrivals.drop_too_far', 'arrivals.duplicate_photo', 'arrivals.daily_limit', 'arrivals.already_released', 'arrivals.watch_limit', 'arrivals.reason_required', 'arrivals.wrong_category', 'arrivals.sizes_not_used', 'arrivals.unknown_model', 'arrivals.verification_required',
  'voice.disabled', 'voice.consent_needed', 'voice.daily_limit', 'voice.busy', 'voice.too_large', 'voice.empty', 'voice.unsupported_type',
  'payout.not_found', 'payout.own', 'payout.wrong_state', 'payout.reference_used', 'cityops.not_found',
  'cheki.disabled', 'cheki.consent_needed', 'cheki.one_subject', 'cheki.district_invalid', 'cheki.category_invalid', 'cheki.already_booked', 'cheki.too_many_open', 'cheki.not_found', 'cheki.not_inspector', 'cheki.conduct_outdated', 'cheki.own_application', 'cheki.wrong_state', 'cheki.not_certified', 'cheki.fees_owed', 'cheki.too_many_jobs', 'cheki.taken', 'cheki.conflict_of_interest', 'cheki.payment_ref_required', 'cheki.incomplete', 'cheki.subject_gone', 'cheki.reference_used', 'cheki.more_than_owed', 'cheki.complaint_late', 'cheki.already_complained', 'cheki.already_audited', 'cheki.checklist_invalid',
  'auth.role_required', 'business.role_required', 'business.not_found',
  'item.not_found', 'item.attributes_invalid', 'item.grade_not_for_service', 'item.stock_not_for_service',
  'template.not_found', 'template.title_too_short',
  'field.required', 'field.invalid_option', 'field.too_long', 'field.unknown',
  'verification.already_verified', 'verification.attestation_required', 'verification.evidence_required',
  'verification.not_open', 'verification.not_waiting', 'verification.note_required', 'verification.profile_incomplete',
  'verification.reason_required', 'verification.request_open', 'verification.self_review', 'verification.trusted_admin_only',
  'verification.trusted_too_early', 'verification.no_change', 'verification.not_found', 'verification.bad_decision',
  'premises.too_far', 'premises.photos_missing', 'premises.consent_missing', 'premises.checklist_failed',
  'premises.no_pin', 'premises.checklist_incomplete',
  'qr_kit.in_use', 'qr_kit.not_available', 'qr_kit.not_found', 'qr_kit.voided',
  'claim.expired', 'claim.not_found', 'role.unknown', 'roles.self_demotion', 'agent.daily_limit',
  'search.distance_needs_point', 'search.lat_lng_together', 'search.radius_needs_point',
  'request.daily_limit', 'request.closed', 'request.not_found', 'request.fault_invalid', 'request.district_invalid',
  'request.category_invalid', 'request.phone_required', 'guest.session_expired',
  'phone.invalid', 'media.too_large', 'media.too_many_pending', 'media.invalid_image', 'media.unsupported_type',
  'media.malware', 'media.too_many_pixels', 'media.wrong_purpose',
  'request.has_approved_quote', 'request.walk_in_daily_limit',
  'quote.not_found', 'quote.not_editable', 'quote.not_open', 'quote.expired', 'quote.withdrawn', 'quote.superseded',
  'quote.declined', 'quote.not_chosen', 'quote.already_approved', 'quote.request_closed', 'quote.request_already_approved',
  'quote.draft_exists', 'quote.total_required', 'quote.total_too_large', 'quote.line_item_invalid', 'quote.shop_inactive',
  'precondition.required', 'precondition.failed',
  'ticket.not_found', 'ticket.invalid_transition', 'ticket.cancel_reason_required', 'ticket.cancel_reason_unexpected', 'ticket.evidence_required',
  'ticket.final', 'ticket.not_ready', 'ticket.cancel_not_allowed', 'ticket.card_not_available', 'ticket.invalid_stage', 'ticket.invalid_photos',
  'ticket.photo_already_attached', 'ticket.too_many_photos_stage', 'ticket.too_many_photos', 'ticket.photo_not_found',
  'review.not_collected', 'review.window_closed', 'review.no_evidence', 'review.already_exists', 'review.not_found', 'review.hidden',
  'review.already_replied', 'review.invalid_reason',
  'report.invalid', 'report.already_sent', 'report.not_found', 'report.already_handled', 'report.not_a_review', 'report.invalid_action', 'report.own_message', 'report.not_a_message',
  'conversation.closed', 'conversation.you_blocked', 'conversation.closed_to_you', 'conversation.slow_down', 'conversation.daily_limit',
  'conversation.wait_for_reply', 'conversation.quick_reply_unknown', 'conversation.empty', 'conversation.saved_replies_full',
  'conversation.saved_reply_not_found', 'conversation.not_found', 'conversation.message_not_found', 'media.not_usable',
  'mfa.code_invalid', 'mfa.locked', 'mfa.already_enrolled', 'mfa.not_enrolled', 'mfa.not_started', 'mfa.required_for_role',
  'mfa.cannot_reset_self', 'mfa.step_up_required', 'mfa.enrolment_required', 'mfa.one_code_required',
  'model.exists', 'model.not_found', 'model.source_required', 'health.answers_invalid', 'reminder.not_found',
  'billing.plan_not_found', 'billing.plan_fixed', 'billing.price_required', 'billing.invoice_open', 'billing.invoice_not_found', 'billing.months_invalid', 'billing.plan_unavailable', 'billing.invoice_state', 'billing.txn_invalid', 'billing.txn_used', 'billing.amount_mismatch', 'billing.proof_not_met', 'billing.no_subscription', 'billing.own_shop', 'billing.not_pilot',
  'payment.unavailable', 'payment.phone_invalid', 'payment.in_progress', 'payment.limit_reached', 'payment.not_found', 'payment.not_in_review', 'payment.cannot_apply', 'payment.refund_ref_required', 'payment.refund_in_progress', 'payment.cannot_refund', 'transfer.not_found',
  'deposit.unavailable', 'deposit.not_found', 'deposit.over_limit', 'deposit.state', 'deposit.not_enough_held', 'deposit.disputed', 'deposit.nothing_to_settle',
  'commission.terms_required', 'commission.off', 'commission.terms_changed', 'commission.not_challengeable', 'commission.already_decided', 'commission.nothing_owed', 'commission.reference_used', 'commission.review_not_found', 'report.month_invalid',
  'reconciliation.period_invalid', 'reconciliation.file_invalid', 'reconciliation.not_found', 'reconciliation.already_resolved',
  'business.not_active', 'listing.not_found', 'listing.grade_too_high', 'listing.defects_required', 'listing.photos_required', 'listing.too_many_photos', 'listing.category_invalid', 'listing.device_already_listed', 'listing.device_moved', 'listing.transfer_pending', 'listing.seller_must_hold', 'listing.wrong_state', 'listing.limit_reached', 'listing.verification_required', 'listing.already_reported', 'listing.own', 'listing.sale_already_verified', 'tradein.not_found', 'tradein.wrong_state', 'tradein.already_open', 'tradein.limit_reached', 'tradein.daily_limit', 'tradein.transfer_pending', 'tradein.district_invalid', 'tradein.own', 'tradein.verification_required', 'tradein.enough_offers', 'tradein.offer_not_found', 'tradein.same_amount', 'tradein.revision_pending', 'tradein.code_wrong', 'supplier.not_registered', 'supplier.phone_required', 'supplier.reason_required', 'supplier.wrong_state', 'supplier.not_found', 'supplier.not_approved', 'parts.category_invalid', 'parts.too_many_models', 'parts.limit_reached', 'parts.sku_taken', 'parts.not_found', 'parts.import_too_big', 'parts.search_needs_target', 'parts.search_limit',
  'partorder.no_suppliers', 'partorder.too_many_suppliers', 'partorder.limit_reached', 'partorder.daily_limit', 'partorder.not_found', 'partorder.wrong_state', 'partorder.hold_lapsed', 'partorder.supplier_unavailable', 'partorder.not_enough_stock', 'partorder.offer_invalid', 'partorder.reason_invalid',
  'device.already_corrected', 'device.cannot_record', 'device.category_invalid', 'device.category_mismatch', 'device.daily_limit', 'device.date_in_future', 'device.event_not_found', 'device.health_empty', 'device.identifier_fixed', 'device.identifier_in_use', 'device.imei_invalid', 'device.limit_reached', 'device.model_invalid', 'device.not_active', 'device.not_found', 'device.note_empty', 'device.note_not_found', 'device.outcome', 'device.part_grade', 'device.repair_already_recorded', 'device.serial_invalid', 'device.share_not_found', 'device.share_too_long', 'device.storage_invalid', 'device.too_many_notes', 'device.too_many_shares', 'device.transfer_not_found', 'device.transfer_own',
  'fleet.not_found', 'fleet.role_required', 'fleet.closed', 'fleet.too_many', 'fleet.requests_open', 'fleet.already_member', 'fleet.invitation_exists', 'fleet.members_full', 'fleet.departments_full', 'fleet.department_exists', 'fleet.department_not_found', 'fleet.last_admin', 'fleet.asset_tag_used', 'fleet.too_long', 'fleet.category_unknown', 'fleet.date_invalid', 'fleet.price_invalid', 'fleet.row_duplicate', 'fleet.line_repeated', 'fleet.too_many_lines', 'fleet.too_many_requests', 'fleet.device_leaving', 'fleet.device_in_request', 'fleet.wrong_state', 'fleet.work_started', 'fleet.devices_held', 'fleet.shop_unavailable', 'fleet.request_not_found', 'fleet.quote_not_found', 'fleet.own_request', 'fleet.quote_incomplete', 'fleet.quote_empty', 'fleet.quote_too_large', 'fleet.line_not_found', 'fleet.district_invalid', 'fleet.verification_required', 'fleet.period_invalid',
  'social.disabled', 'social.follow_limit', 'social.follow_not_found', 'social.target_not_found', 'social.post_not_found', 'social.post_limit', 'social.too_many_photos', 'social.verification_required', 'social.unknown_model', 'social.reason_required', 'social.not_an_offer', 'social.already_promoted', 'social.promotion_too_soon', 'social.too_soon', 'social.no_audience', 'social.sends_disabled', 'marketing.wording_outdated', 'notifications.no_phone',
]);

const LIMIT_CAPS = new Set(['catalog.items_max', 'shop.photos_max', 'shop.categories_max', 'staff.members_max', 'quotes.monthly_limit']);

/** Plan-limit problems name the capability and the ceiling: "Your plan allows 25 listings". */
export function limitRef(body: Record<string, unknown>): MessageRef {
  const cap = String(body['capability'] ?? '');
  return {
    key: LIMIT_CAPS.has(cap) ? `problems.limits.${cap.replace('.', '_')}` : 'problems.limits.generic',
    values: { limit: Number(body['limit'] ?? 0) },
  };
}

/** Friendly copy for any API failure. The server `detail` is never shown. */
export function problemRef(error: unknown): MessageRef {
  if (error instanceof ApiError) {
    if (error.code === 'entitlement.limit_reached') return limitRef(error.body);
    if (KNOWN_PROBLEMS.has(error.code)) return { key: `problems.${error.code}` };
    if (error.code === 'validation.failed') {
      const known = error.fieldErrors.find((e) => KNOWN_PROBLEMS.has(e.code));
      if (known) return { key: `problems.${known.code}` };
    }
    if (error.status === 403) return { key: 'problems.forbidden' };
  }
  return messageFor(error);
}

/** Every distinct known per-field problem (the agent form lists all failed premises rules). */
export function fieldProblemRefs(error: unknown): MessageRef[] {
  if (!(error instanceof ApiError)) return [];
  const codes = [...new Set(error.fieldErrors.map((e) => e.code).filter((c) => KNOWN_PROBLEMS.has(c)))];
  return codes.map((c) => ({ key: `problems.${c}` }));
}

export const fieldCode = (error: unknown, field: string): string | null =>
  error instanceof ApiError ? (error.fieldErrors.find((e) => e.field === field)?.code ?? null) : null;
