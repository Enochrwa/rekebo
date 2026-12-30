import { unwrap, type AuthManager } from '@rekebo/api-client';
import { resizeImage, type Uploaded } from '@/features/shop/images';

/** Report photos have their own upload endpoints, so the general upload API is unchanged. */
export async function uploadInspectionPhoto(auth: AuthManager, file: File): Promise<Uploaded> {
  const blob = await resizeImage(file, 1600);
  const created = unwrap(
    await auth.client.POST('/v1/cheki/photos', { body: { content_type: (blob.type || file.type) as 'image/jpeg', size_bytes: blob.size } }),
  );
  const put = await fetch(created.url, { method: created.method, headers: created.headers, body: blob });
  if (!put.ok) throw new Error(`upload failed: ${put.status}`);
  const done = unwrap(await auth.client.POST('/v1/cheki/photos/{media_id}/complete', { params: { path: { media_id: created.id } } }));
  const variants = Object.fromEntries(Object.entries(done.variants).map(([name, url]) => [name, { url, width: 0, height: 0 }]));
  return { id: done.id, variants };
}
