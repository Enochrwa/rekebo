/** Sauti (S24): put what was heard into a request form, and notice what the customer changed. */

export interface VoiceFields {
  categoryId: string;
  faultCode: string;
  districtId: string;
  description: string;
  urgency: 'today' | 'this_week' | 'flexible';
}

export interface VoiceDraft {
  category_id?: string | null;
  fault_code?: string | null;
  district_id?: string | null;
  urgency?: string | null;
}

export type VoiceField = 'category' | 'fault' | 'district' | 'urgency';

const URGENCY = ['today', 'this_week', 'flexible'] as const;
const DESCRIPTION_MAX = 600;

/**
 * Only fields that were heard are filled; typed text is never overwritten.
 * A new device clears a fault chosen for the old one.
 */
export function applyVoice<T extends VoiceFields>(form: T, draft: VoiceDraft, transcript: string): T {
  const categoryId = draft.category_id || form.categoryId;
  const urgency = URGENCY.find((u) => u === draft.urgency);
  return {
    ...form,
    categoryId,
    faultCode: draft.fault_code || (categoryId === form.categoryId ? form.faultCode : ''),
    districtId: draft.district_id || form.districtId,
    urgency: urgency ?? form.urgency,
    description: form.description.trim() ? form.description : transcript.slice(0, DESCRIPTION_MAX),
  };
}

export function voiceCorrections(sent: VoiceFields, heard: VoiceDraft): VoiceField[] {
  const pairs: [VoiceField, string | null | undefined, string][] = [
    ['category', heard.category_id, sent.categoryId],
    ['fault', heard.fault_code, sent.faultCode],
    ['district', heard.district_id, sent.districtId],
    ['urgency', heard.urgency, sent.urgency],
  ];
  return pairs.filter(([, was, now]) => !!was && was !== now).map(([field]) => field);
}
