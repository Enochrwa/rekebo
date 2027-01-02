import { ApiError, type AuthManager } from '@rekebo/api-client';
import * as ImageManipulator from 'expo-image-manipulator';
import { call } from './call';

/** Longest edge sent over the network; plenty for a repair photo, a fraction of a 12 MP original. */
export const MAX_EDGE = 1600;
export const JPEG_QUALITY = 0.7;

export type PhotoPurpose = 'shop_photo' | 'evidence' | 'request_photo' | 'listing_photo' | 'post_photo' | 'arrival_photo';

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

/** Where a photo upload stands, kept by the caller (the outbox row) so a restart carries on instead of starting over. */
export interface UploadResume {
  /** Asset created on the server whose bytes may or may not have arrived. */
  pendingId?: string | undefined;
  remember(id: string): Promise<void> | void;
}

const failedWith = (e: unknown, ...codes: string[]): boolean => e instanceof ApiError && codes.includes(e.code);
const gone = (e: unknown): boolean => e instanceof ApiError && (e.status === 404 || e.status === 410);

async function putBytes(target: { url: string; method: string; headers: Record<string, string> }, blob: Blob): Promise<void> {
  const put = await fetch(target.url, { method: target.method, headers: target.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
}

/**
 * create → PUT the bytes to the presigned URL → complete (same flow as the web wizard).
 * `uri` is a local file the camera/picker produced; it is compressed here (`compressForUpload`),
 * and the server re-encodes and strips EXIF/GPS regardless.
 *
 * With `resume` the flow survives a dropped connection or a killed app (S10-03): the asset id is
 * remembered right after `create`; on the next try we first ask to finish it (the bytes may have
 * arrived), then ask for a fresh upload URL for the SAME asset, and only start over when the server
 * no longer knows it (expired, gone, or an older server without the endpoint).
 */
export async function uploadPhoto(auth: AuthManager, uri: string, purpose: PhotoPurpose, mime?: string | null, resume?: UploadResume): Promise<Uploaded> {
  const small = await compressForUpload(uri, mime);
  const blob = await (await fetch(small.uri)).blob();
  const finish = (id: string) => call(auth.client.POST('/v1/media/{media_id}/complete', { params: { path: { media_id: id } } }));

  let id = resume?.pendingId;
  if (id) {
    try {
      return { id: (await finish(id)).id };
    } catch (e) {
      if (gone(e)) id = undefined;
      else if (!failedWith(e, 'media.not_uploaded')) throw e;
    }
  }
  if (id) {
    try {
      const target = await call(auth.client.POST('/v1/media/{media_id}/upload-target', { params: { path: { media_id: id } } }));
      await putBytes(target.upload, blob);
      return { id: (await finish(id)).id };
    } catch (e) {
      if (!gone(e) && !failedWith(e, 'media.not_pending')) throw e;
      // The server no longer has this upload open: fall through and start a new one.
    }
  }
  const created = await call(
    auth.client.POST('/v1/media', { body: { purpose, content_type: imageType(blob.type || small.mime), size_bytes: blob.size } }),
  );
  await resume?.remember(created.id);
  await putBytes(created.upload, blob);
  return { id: (await finish(created.id)).id };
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

/** Report photos have their own endpoints too (S23). */
export async function uploadInspectionPhoto(auth: AuthManager, uri: string, mime?: string | null): Promise<Uploaded> {
  const small = await compressForUpload(uri, mime);
  const blob = await (await fetch(small.uri)).blob();
  const created = await call(
    auth.client.POST('/v1/cheki/photos', { body: { content_type: imageType(blob.type || small.mime), size_bytes: blob.size } }),
  );
  const put = await fetch(created.url, { method: created.method, headers: created.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  const done = await call(auth.client.POST('/v1/cheki/photos/{media_id}/complete', { params: { path: { media_id: created.id } } }));
  return { id: done.id };
}
