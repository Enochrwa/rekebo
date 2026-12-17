import type { AuthManager } from '@rekebo/api-client';
import { call } from './call';

export type PhotoPurpose = 'shop_photo' | 'evidence' | 'request_photo' | 'message_photo';

export interface Uploaded {
  id: string;
}

const KNOWN = ['image/jpeg', 'image/png', 'image/webp'] as const;
type Known = (typeof KNOWN)[number];
export const imageType = (mime: string | null | undefined): Known => (KNOWN.find((k) => k === mime) ?? 'image/jpeg');

/**
 * create → PUT the bytes to the presigned URL → complete (same flow as the web wizard).
 * `uri` is a local file the camera/picker produced; it is already JPEG-compressed by the picker,
 * and the server re-encodes and strips EXIF/GPS regardless.
 */
export async function uploadPhoto(auth: AuthManager, uri: string, purpose: PhotoPurpose, mime?: string | null): Promise<Uploaded> {
  const blob = await (await fetch(uri)).blob();
  const created = await call(
    auth.client.POST('/v1/media', { body: { purpose, content_type: imageType(blob.type || mime), size_bytes: blob.size } }),
  );
  const put = await fetch(created.upload.url, { method: created.upload.method, headers: created.upload.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  const done = await call(auth.client.POST('/v1/media/{media_id}/complete', { params: { path: { media_id: created.id } } }));
  return { id: done.id };
}
