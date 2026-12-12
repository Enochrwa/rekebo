import type { Coords } from './search';

/** Exactly the five keys the server requires (backend field.CHECKLIST_KEYS). */
export const CHECKLIST_KEYS = ['signage_visible', 'address_matches', 'equipment_present', 'owner_present', 'open_for_business'] as const;
export type ChecklistKey = (typeof CHECKLIST_KEYS)[number];
export type PremisesResult = 'pass' | 'fail' | 'follow_up';
export const MIN_PHOTOS = 3;
export const MAX_PHOTOS = 12;

export interface PremisesForm {
  checklist: Record<ChecklistKey, boolean>;
  consent: boolean;
  /** Ready evidence media ids, in capture order. */
  photoIds: string[];
  position: Coords | null;
  result: PremisesResult;
  notes: string;
}

export const emptyPremises = (): PremisesForm => ({
  checklist: Object.fromEntries(CHECKLIST_KEYS.map((k) => [k, false])) as Record<ChecklistKey, boolean>,
  consent: false,
  photoIds: [],
  position: null,
  result: 'pass',
  notes: '',
});

export type PremisesProblem = 'consent' | 'photos' | 'position' | 'checklist';

/**
 * Client-side mirror of the server rules, so the agent finds out before leaving the shop.
 * A "pass" needs everything: all five checks ticked, the owner's consent, >= 3 photos and a GPS fix.
 * "fail"/"follow_up" are records of a visit that did not pass: they only need a GPS fix.
 */
export function validatePremises(f: PremisesForm): PremisesProblem[] {
  const problems: PremisesProblem[] = [];
  if (!f.position) problems.push('position');
  if (f.result === 'pass') {
    if (!CHECKLIST_KEYS.every((k) => f.checklist[k])) problems.push('checklist');
    if (!f.consent) problems.push('consent');
    if (new Set(f.photoIds).size < MIN_PHOTOS) problems.push('photos');
  }
  return problems;
}

export function premisesBody(f: PremisesForm) {
  if (!f.position) throw new Error('premises.no_position');
  return {
    checklist: { ...f.checklist },
    owner_consented: f.consent,
    visit_lat: f.position.lat,
    visit_lng: f.position.lng,
    photo_media_ids: [...new Set(f.photoIds)],
    result: f.result,
    notes: f.notes.trim() || null,
  };
}
