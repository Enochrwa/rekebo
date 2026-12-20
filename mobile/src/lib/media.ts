import type { AuthManager } from '@rekebo/api-client';
import * as ImageManipulator from 'expo-image-manipulator';
import { call } from './call';

/** Longest edge sent over the network; plenty for a repair photo, a fraction of a 12 MP original. */
export const MAX_EDGE = 1600;
export const JPEG_QUALITY = 0.7;

export type PhotoPurpose = 'shop_photo' | 'evidence' | 'request_photo';

export interface Uploaded {
  id: string;
}

const KNOWN = ['image/jpeg', 'image/png', 'image/webp'] as const;
type Known = (typeof KNOWN)[number];
export const imageType = (mime: string | null | undefined): Known => (KNOWN.find((k) => k === mime) ?? 'image/jpeg');

/**
 * Shrinks a local photo before it leaves the phone: longest edge ≤ 1600 px, JPEG at 0.7 quality (a few hundred KB
 * instead of several MB on 3G). GIFs and unknown types are sent as they are, and so is the original if the
 * manipulator fails. The re-encode also drops EXIF; the server strips it again regardless.
 */
export async function compressForUpload(uri: string, mime?: string | null): Promise<{ uri: string; mime: string | null }> {
  if (mime && !KNOWN.includes(mime as Known)) return { uri, mime };
  try {
    const loaded = await ImageManipulator.ImageManipulator.manipulate(uri).renderAsync();
    // Only ever shrink: the target is the longest side, so the other side follows.
    const image =
      Math.max(loaded.width, loaded.height) > MAX_EDGE
        ? await ImageManipulator.ImageManipulator.manipulate(loaded)
            .resize(loaded.width >= loaded.height ? { width: MAX_EDGE } : { height: MAX_EDGE })
            .renderAsync()
        : loaded;
    const saved = await image.saveAsync({ compress: JPEG_QUALITY, format: ImageManipulator.SaveFormat.JPEG });
    return { uri: saved.uri, mime: 'image/jpeg' };
  } catch {
    return { uri, mime: mime ?? null };
  }
}

/**
 * create → PUT the bytes to the presigned URL → complete (same flow as the web wizard).
 * `uri` is a local file the camera/picker produced; it is compressed here (`compressForUpload`),
 * and the server re-encodes and strips EXIF/GPS regardless.
 */
export async function uploadPhoto(auth: AuthManager, uri: string, purpose: PhotoPurpose, mime?: string | null): Promise<Uploaded> {
  const small = await compressForUpload(uri, mime);
  const blob = await (await fetch(small.uri)).blob();
  const created = await call(
    auth.client.POST('/v1/media', { body: { purpose, content_type: imageType(blob.type || small.mime), size_bytes: blob.size } }),
  );
  const put = await fetch(created.upload.url, { method: created.upload.method, headers: created.upload.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  const done = await call(auth.client.POST('/v1/media/{media_id}/complete', { params: { path: { media_id: created.id } } }));
  return { id: done.id };
}

/** Chat photos have their own endpoints; the upload API above is unchanged for older app versions. */
export async function uploadChatPhoto(auth: AuthManager, uri: string, mime?: string | null): Promise<Uploaded> {
  const small = await compressForUpload(uri, mime);
  const blob = await (await fetch(small.uri)).blob();
  const created = await call(
    auth.client.POST('/v1/conversations/photos', { body: { content_type: imageType(blob.type || small.mime), size_bytes: blob.size } }),
  );
  const put = await fetch(created.url, { method: created.method, headers: created.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  const done = await call(auth.client.POST('/v1/conversations/photos/{media_id}/complete', { params: { path: { media_id: created.id } } }));
  return { id: done.id };
}
