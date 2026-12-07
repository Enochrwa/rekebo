import { normalisePhone } from '@rekebo/validators';
import { PRESET_WEEK, toHourPayload, type Schedule } from './hours';
import { slugify } from './slug';

export const STEPS = ['basics', 'where', 'services', 'look', 'contact', 'review'] as const;
export type StepId = (typeof STEPS)[number];
export const MAX_CATEGORIES = 8;
export const MAX_PHOTOS = 3;

export interface UploadedMedia {
  id: string;
  previewUrl: string;
}
export type SlugStatus = 'idle' | 'checking' | 'available' | `slug.${string}`;

export interface WizardState {
  step: number;
  name: string;
  slug: string;
  slugTouched: boolean;
  story: string;
  lang: 'rw' | 'en' | 'fr';
  provinceId: string;
  districtId: string;
  /** Optional finer area; when set it is what we send as `admin_area_id`. */
  sectorId: string;
  hint: string;
  location: { lat: number; lng: number } | null;
  categoryIds: string[];
  logo: UploadedMedia | null;
  cover: UploadedMedia | null;
  photos: UploadedMedia[];
  phone: string;
  whatsapp: string;
  sameWhatsapp: boolean;
  schedule: Schedule;
}

export const initialState = (lang: WizardState['lang'] = 'rw'): WizardState => ({
  step: 0, name: '', slug: '', slugTouched: false, story: '', lang, provinceId: '', districtId: '', sectorId: '', hint: '',
  location: null, categoryIds: [], logo: null, cover: null, photos: [], phone: '', whatsapp: '',
  sameWhatsapp: true, schedule: PRESET_WEEK(),
});

export type Action =
  | { type: 'patch'; patch: Partial<WizardState> }
  | { type: 'name'; name: string }
  | { type: 'slug'; slug: string }
  | { type: 'toggleCategory'; id: string }
  | { type: 'goto'; step: number };

export function reducer(s: WizardState, a: Action): WizardState {
  switch (a.type) {
    case 'patch':
      return { ...s, ...a.patch };
    case 'name':
      // Until the owner edits the link by hand, it follows the name.
      return { ...s, name: a.name, slug: s.slugTouched ? s.slug : slugify(a.name) };
    case 'slug':
      return { ...s, slug: a.slug.toLowerCase().replace(/\s+/g, '-'), slugTouched: true };
    case 'toggleCategory': {
      const has = s.categoryIds.includes(a.id);
      if (!has && s.categoryIds.length >= MAX_CATEGORIES) return s;
      return { ...s, categoryIds: has ? s.categoryIds.filter((c) => c !== a.id) : [...s.categoryIds, a.id] };
    }
    case 'goto':
      return { ...s, step: Math.min(Math.max(a.step, 0), STEPS.length - 1) };
  }
}

/** i18n key of the reason the step cannot be left yet, or null when it can. */
export function stepError(step: StepId, s: WizardState, slug: SlugStatus): string | null {
  switch (step) {
    case 'basics':
      if (s.name.trim().length < 2) return 'wizard.basics.nameLabel';
      return slug === 'available' ? null : 'wizard.basics.slugChecking';
    case 'where':
      return s.districtId ? null : 'wizard.where.districtLabel';
    case 'services':
      return s.categoryIds.length >= 1 ? null : 'wizard.services.intro';
    case 'contact': {
      const contacts = [s.phone, s.sameWhatsapp ? '' : s.whatsapp].map((v) => v.trim()).filter(Boolean);
      if (contacts.length === 0 || contacts.some((c) => normalisePhone(c) === null)) return 'auth.errors.phoneInvalid';
      return null;
    }
    default:
      return null;
  }
}

export function buildCreateBody(s: WizardState) {
  const phone = s.phone.trim() ? normalisePhone(s.phone) : null;
  const whatsapp = s.sameWhatsapp ? phone : s.whatsapp.trim() ? normalisePhone(s.whatsapp) : null;
  return {
    name: s.name.trim(),
    slug: s.slug,
    lang: s.lang,
    admin_area_id: s.sectorId || s.districtId,
    address_hint: s.hint.trim() || null,
    description: s.story.trim() || null,
    location: s.location,
    contact_phone: phone,
    whatsapp_phone: whatsapp,
    category_ids: s.categoryIds,
    hours: toHourPayload(s.schedule),
    logo_media_id: s.logo?.id ?? null,
    cover_media_id: s.cover?.id ?? null,
    photo_media_ids: s.photos.map((p) => p.id),
  };
}
