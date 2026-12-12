export const CHECKLIST_KEYS = ['signage_visible', 'address_matches', 'equipment_present', 'owner_present', 'open_for_business'] as const;
export type ChecklistKey = (typeof CHECKLIST_KEYS)[number];
export const MIN_PHOTOS = 3;
export type VisitResult = 'pass' | 'fail' | 'follow_up';

export interface PremisesForm {
  checklist: Record<ChecklistKey, boolean>;
  ownerConsented: boolean;
  photoCount: number;
  pin: { lat: number; lng: number } | null;
  result: VisitResult;
}

export const emptyChecklist = (): Record<ChecklistKey, boolean> => Object.fromEntries(CHECKLIST_KEYS.map((k) => [k, false])) as Record<ChecklistKey, boolean>;

/**
 * Client mirror of the server's premises rules. Marking a visit `pass` (which grants the Verified
 * badge) needs every checklist item, the owner's consent, ≥3 photos and a GPS pin; `fail` and
 * `follow_up` only need a pin (the API always wants coordinates). `premises.too_far` can only be
 * judged by the server (it knows where the shop is pinned).
 */
export function validatePremises(f: PremisesForm): string[] {
  const out: string[] = [];
  if (!f.pin) out.push('premises.no_pin');
  if (f.result !== 'pass') return out;
  if (!CHECKLIST_KEYS.every((k) => f.checklist[k])) out.push('premises.checklist_failed');
  if (!f.ownerConsented) out.push('premises.consent_missing');
  if (f.photoCount < MIN_PHOTOS) out.push('premises.photos_missing');
  return out;
}

export function premisesBody(f: PremisesForm, photoIds: string[], notes: string) {
  return {
    checklist: f.checklist, owner_consented: f.ownerConsented,
    visit_lat: f.pin!.lat, visit_lng: f.pin!.lng,
    photo_media_ids: photoIds, result: f.result, notes: notes.trim() || null,
  };
}
