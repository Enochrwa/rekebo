export type Decision = 'approve' | 'reject' | 'needs_info';
export const REJECT_REASONS = ['id_unreadable', 'id_mismatch', 'premises_not_shown', 'duplicate', 'incomplete', 'other'] as const;
export type RejectReason = (typeof REJECT_REASONS)[number];

export interface DecisionForm {
  decision: Decision;
  identityChecked: boolean;
  premisesChecked: boolean;
  reason: RejectReason | '';
  note: string;
}

/**
 * Reviewer decision rules (mirror of the server): approving needs BOTH attestations (identity and
 * premises checked by a person); rejecting needs a reason code; asking for more needs a note.
 * Returns a problem code or null when the decision may be sent.
 */
export function validateDecision(f: DecisionForm): string | null {
  switch (f.decision) {
    case 'approve':
      return f.identityChecked && f.premisesChecked ? null : 'verification.attestation_required';
    case 'reject':
      return f.reason ? null : 'verification.reason_required';
    case 'needs_info':
      return f.note.trim() ? null : 'verification.note_required';
  }
}

export function decisionBody(f: DecisionForm) {
  const note = f.note.trim() || null;
  switch (f.decision) {
    case 'approve':
      return { decision: 'approve' as const, identity_checked: true, premises_checked: true, note };
    case 'reject':
      return { decision: 'reject' as const, identity_checked: false, premises_checked: false, reason: f.reason as RejectReason, note };
    case 'needs_info':
      return { decision: 'needs_info' as const, identity_checked: false, premises_checked: false, note };
  }
}

/** Server wants `^[a-z0-9_]{3,40}$` for tier/moderation reasons; make typing forgiving. */
export function toReasonCode(input: string): string {
  return input.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 40);
}
export const validReason = (code: string) => /^[a-z0-9_]{3,40}$/.test(code);
