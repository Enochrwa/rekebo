export const MIN_EVIDENCE = 2;
export const MAX_EVIDENCE = 12;
export const MAX_NOTE = 500;

/** Owner request: at least two evidence photos (ID + proof of premises), note within limit. */
export function validateRequest(evidenceCount: number, note: string): string | null {
  if (evidenceCount < MIN_EVIDENCE) return 'verification.evidence_required';
  if (note.length > MAX_NOTE) return 'field.too_long';
  return null;
}

export const isOpen = (status: string) => status === 'pending' || status === 'needs_info';
