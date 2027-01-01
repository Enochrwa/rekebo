import { unwrap, type ApiClient, type AuthManager } from '@rekebo/api-client';

export type Purpose = 'shop_logo' | 'shop_cover' | 'shop_photo' | 'evidence' | 'request_photo' | 'listing_photo' | 'post_photo' | 'arrival_photo';
export const MAX_EDGE: Record<Purpose, number> = { shop_logo: 512, shop_cover: 1600, shop_photo: 1600, evidence: 1600, request_photo: 1600, listing_photo: 1600, post_photo: 1600, arrival_photo: 1600 };

/** Largest size that fits `max` on its longest edge, never upscaling. */
export function fitWithin(width: number, height: number, max: number): { width: number; height: number } {
  const scale = Math.min(1, max / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

/**
 * Shrink a camera photo before it leaves the phone (a 12 MP photo is ~4 MB; on a 3G connection that
 * is minutes). Drawing through a canvas also applies the EXIF rotation and drops every metadata
 * tag, so GPS never leaves the device — the server strips it again regardless.
 */
export async function resizeImage(file: File, maxEdge: number, quality = 0.82): Promise<Blob> {
  if (typeof createImageBitmap !== 'function') return file;
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const { width, height } = fitWithin(bitmap.width, bitmap.height, maxEdge);
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    canvas.getContext('2d')?.drawImage(bitmap, 0, 0, width, height);
    bitmap.close?.();
    const blob = await new Promise<Blob | null>((r) => canvas.toBlob(r, 'image/jpeg', quality));
    return blob && blob.size < file.size ? blob : file;
  } catch {
    return file; // not decodable here (e.g. HEIC): the server decides
  }
}

export interface Uploaded {
  id: string;
  variants: Record<string, { url: string; width: number; height: number }>;
}

/** create → PUT bytes to the presigned URL → complete. Returns the READY media record. */
export async function uploadImage(auth: AuthManager, file: File, purpose: Purpose): Promise<Uploaded> {
  const blob = await resizeImage(file, MAX_EDGE[purpose]);
  const contentType = blob.type || file.type;
  const created = unwrap(
    await auth.client.POST('/v1/media', {
      body: { purpose, content_type: contentType as 'image/jpeg', size_bytes: blob.size },
    }),
  );
  const put = await fetch(created.upload.url, { method: created.upload.method, headers: created.upload.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  return unwrap(await auth.client.POST('/v1/media/{media_id}/complete', { params: { path: { media_id: created.id } } })) as Uploaded;
}

/** The same three steps for someone who only verified a phone (guest token, no account). */
export async function uploadGuestImage(client: ApiClient, guestToken: string, file: File): Promise<Uploaded> {
  const header = { 'X-Guest-Token': guestToken };
  const blob = await resizeImage(file, MAX_EDGE.request_photo);
  const created = unwrap(
    await client.POST('/v1/guest/media', {
      params: { header },
      body: { purpose: 'request_photo', content_type: (blob.type || file.type) as 'image/jpeg', size_bytes: blob.size },
    }),
  );
  const put = await fetch(created.upload.url, { method: created.upload.method, headers: created.upload.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  return unwrap(await client.POST('/v1/guest/media/{media_id}/complete', { params: { header, path: { media_id: created.id } } })) as Uploaded;
}
