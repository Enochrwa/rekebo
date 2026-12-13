import { unwrap, type ApiClient, type AuthManager } from '@rekebo/api-client';
import { MAX_EDGE, resizeImage, uploadImage } from '@/features/shop/images';

export interface RequestDraft {
  categoryId: string;
  districtId: string;
  faultCode: string;
  description: string;
  urgency: 'today' | 'this_week' | 'flexible';
  coords: { lat: number; lng: number } | null;
  sharePhone: boolean;
  whatsapp: boolean;
  sms: boolean;
  acceptTerms: boolean;
}

export const emptyDraft: RequestDraft = {
  categoryId: '', districtId: '', faultCode: '', description: '', urgency: 'this_week',
  coords: null, sharePhone: false, whatsapp: false, sms: false, acceptTerms: false,
};

export const isComplete = (d: RequestDraft): boolean =>
  !!d.categoryId && !!d.districtId && d.description.trim().length >= 10 && d.acceptTerms;

export function toBody(d: RequestDraft, photoIds: string[]) {
  return {
    category_id: d.categoryId,
    district_id: d.districtId,
    description: d.description.trim(),
    fault_code: d.faultCode || null,
    urgency: d.urgency,
    lat: d.coords?.lat ?? null,
    lng: d.coords?.lng ?? null,
    share_phone: d.sharePhone,
    notify_channels: [...(d.whatsapp ? (['whatsapp'] as const) : []), ...(d.sms ? (['sms'] as const) : [])],
    photo_media_ids: photoIds,
    accept_terms: d.acceptTerms,
  };
}

/** Upload one request photo as a guest (token) or as the signed-in user. */
export async function uploadRequestPhoto(
  file: File,
  who: { guestToken: string; client: ApiClient } | { auth: AuthManager },
): Promise<string> {
  if ('auth' in who) return (await uploadImage(who.auth, file, 'request_photo')).id;
  const header = { 'X-Guest-Token': who.guestToken };
  const blob = await resizeImage(file, MAX_EDGE.request_photo);
  const created = unwrap(
    await who.client.POST('/v1/guest/media', {
      params: { header },
      body: { purpose: 'request_photo', content_type: (blob.type || file.type) as 'image/jpeg', size_bytes: blob.size },
    }),
  );
  const put = await fetch(created.upload.url, { method: created.upload.method, headers: created.upload.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  unwrap(await who.client.POST('/v1/guest/media/{media_id}/complete', { params: { header, path: { media_id: created.id } } }));
  return created.id;
}
