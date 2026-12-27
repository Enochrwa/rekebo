import { unwrap, type AuthManager, type components } from '@rekebo/api-client';
import { resizeImage } from '@/features/shop/images';

export type Device = components['schemas']['DeviceOut'];
export type DeviceSummary = components['schemas']['DeviceSummaryOut'];
export type PassportEvent = components['schemas']['PassportEventOut'];
export type Share = components['schemas']['ShareOut'];
export type Scope = components['schemas']['ShareIn']['scope'][number];
export type Health = components['schemas']['HealthIn'];
export type Acquired = NonNullable<components['schemas']['RegisterDeviceIn']['acquired_from']>;

export const SCOPES: readonly Scope[] = ['identity', 'health', 'history', 'value'];
export const ACQUIRED: readonly Acquired[] = ['shop_new', 'shop_used', 'private', 'gift', 'other'];
export const SCREEN_STATES = ['intact', 'scratched', 'cracked'] as const;
export const BATTERY_STATES = ['good', 'drains_fast', 'swollen', 'replaced', 'unknown'] as const;
export const SHOP_EVENT_TYPES = ['inspected', 'part_replaced', 'upgraded'] as const;
export const COMPONENTS = ['screen', 'battery', 'charging_port', 'camera', 'speaker', 'microphone', 'board', 'software', 'storage', 'memory', 'casing', 'compressor', 'panel', 'other'] as const;
export const GRADES = ['genuine', 'oem', 'aftermarket_good', 'aftermarket_basic', 'refurbished', 'used'] as const;
export const OUTCOMES = ['pass', 'attention', 'fail'] as const;
export const CORRECTION_REASONS = ['wrong_device', 'wrong_component', 'entered_by_mistake'] as const;
export const DISPOSE_REASONS = ['recycled', 'lost', 'broken', 'other'] as const;

export type T = (key: string, values?: Record<string, string | number>) => string;

/** Name shown for a device: the owner's nickname, else brand + model, else the category. */
export function deviceName(d: Pick<DeviceSummary, 'nickname' | 'brand' | 'model_name' | 'category'>): string {
  if (d.nickname) return d.nickname;
  const named = [d.brand, d.model_name].filter(Boolean).join(' ');
  return named || d.category;
}

/** The numbers an IMEI/serial line may show. Never more than the last four. */
export function identifierLines(d: { imei_last4?: string | null; serial_last4?: string | null }, t: T): string[] {
  return [d.imei_last4 ? t('passport.imeiEnding', { n: d.imei_last4 }) : null, d.serial_last4 ? t('passport.serialEnding', { n: d.serial_last4 }) : null].filter((x): x is string => x !== null);
}

/** One short line per fact an event carries, in the viewer's language. */
export function detailLines(e: Pick<PassportEvent, 'details'>, t: T): string[] {
  const d = e.details;
  const out: string[] = [];
  if (d.component) out.push(t(`passport.component.${d.component}`));
  if (d.part_grade) out.push(t(`passport.grade.${d.part_grade}`));
  if (d.outcome) out.push(t(`passport.outcome.${d.outcome}`));
  if (d.evidence_photos) out.push(t('passport.details.photos', { n: d.evidence_photos }));
  if (d.customer_confirmed) out.push(t('passport.details.confirmed'));
  if (d.warranty_days) out.push(t('passport.details.warranty', { n: d.warranty_days }));
  if (d.battery_health_pct != null) out.push(t('passport.details.battery', { n: d.battery_health_pct }));
  if (d.battery_state) out.push(t(`passport.form.batteryState.${d.battery_state}`));
  if (d.screen_state) out.push(t(`passport.form.screenState.${d.screen_state}`));
  if (d.storage_total_gb != null && d.storage_free_gb != null) out.push(t('passport.details.storage', { free: d.storage_free_gb, total: d.storage_total_gb }));
  if (d.powers_on != null) out.push(t(d.powers_on ? 'passport.details.powersOn' : 'passport.details.powersOff'));
  if (d.reason) out.push(t('passport.details.reason', { reason: t(`passport.reason.${d.reason}`) }));
  return out;
}

export const dayLabel = (iso: string | null | undefined): string => (iso ? new Date(iso).toISOString().slice(0, 10) : '');

/** Pure form → request body: empty fields are omitted so nothing is sent as ''. */
export interface RegisterForm {
  category_id: string; brand: string; model_name: string; nickname: string; imei: string; serial: string;
  acquired_on: string; acquired_from: Acquired | ''; price: string; receipt: string | null;
  powers_on: boolean | null; screen: string; battery: string; battery_pct: string; storage_total: string; storage_free: string;
}
export const emptyRegisterForm = (): RegisterForm => ({
  category_id: '', brand: '', model_name: '', nickname: '', imei: '', serial: '', acquired_on: '', acquired_from: '', price: '', receipt: null,
  powers_on: null, screen: '', battery: '', battery_pct: '', storage_total: '', storage_free: '',
});

const int = (s: string): number | null => (/^\d+$/.test(s.trim()) ? Number(s.trim()) : null);

export function healthBody(f: Pick<RegisterForm, 'powers_on' | 'screen' | 'battery' | 'battery_pct' | 'storage_total' | 'storage_free'>): Health | null {
  const h: Health = {};
  if (f.powers_on !== null) h.powers_on = f.powers_on;
  if (f.screen) h.screen_state = f.screen as (typeof SCREEN_STATES)[number];
  if (f.battery) h.battery_state = f.battery as (typeof BATTERY_STATES)[number];
  const pct = int(f.battery_pct); if (pct !== null) h.battery_health_pct = Math.min(100, pct);
  const total = int(f.storage_total); if (total !== null) h.storage_total_gb = total;
  const free = int(f.storage_free); if (free !== null) h.storage_free_gb = free;
  return Object.keys(h).length ? h : null;
}

export function registerBody(f: RegisterForm): components['schemas']['RegisterDeviceIn'] {
  const body: components['schemas']['RegisterDeviceIn'] = { category_id: f.category_id };
  if (f.brand.trim()) body.brand = f.brand.trim();
  if (f.model_name.trim()) body.model_name = f.model_name.trim();
  if (f.nickname.trim()) body.nickname = f.nickname.trim();
  if (f.imei.trim()) body.imei = f.imei.trim();
  if (f.serial.trim()) body.serial = f.serial.trim();
  if (f.acquired_on) body.acquired_on = f.acquired_on;
  if (f.acquired_from) body.acquired_from = f.acquired_from;
  const price = int(f.price); if (price !== null) body.price_amount = price;
  if (f.receipt) body.receipt_media_id = f.receipt;
  const health = healthBody(f); if (health) body.health = health;
  return body;
}

/** Receipts are private: they have their own upload endpoints and never get a public variant. */
export async function uploadReceipt(auth: AuthManager, file: File): Promise<string> {
  const blob = await resizeImage(file, 1600);
  const created = unwrap(await auth.client.POST('/v1/me/devices/receipts', { body: { content_type: (blob.type || file.type) as 'image/jpeg', size_bytes: blob.size } }));
  const put = await fetch(created.upload.url, { method: created.upload.method, headers: created.upload.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  unwrap(await auth.client.POST('/v1/me/devices/receipts/{media_id}/complete', { params: { path: { media_id: created.id } } }));
  return created.id;
}

/** Plain-text share message for WhatsApp, the way people actually pass things around here. */
export const passportShareText = (name: string, url: string): string => `${name}\n${url}`;
