import { useRef, useState } from 'react';
import { Image, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { pickPhoto, takePhoto, type CaptureResult } from '@/lib/device';
import { useI18n } from '@/lib/i18n';
import { uploadPhoto, type PhotoPurpose } from '@/lib/media';
import { Banner, Button, ErrorBanner, Muted, useTheme } from '@/ui';

export interface Photo {
  id: string;
  uri: string;
}

/**
 * Capture → upload (create, PUT, complete) one photo at a time, so a dropped connection loses one
 * photo, not the batch. `cameraOnly` is for evidence, which must be taken on the spot.
 */
export function PhotoStrip({
  photos, onChange, purpose, max, cameraOnly, label, upload,
}: {
  photos: Photo[]; onChange: (p: Photo[]) => void; purpose: PhotoPurpose; max: number; cameraOnly?: boolean; label: string;
  /** Overrides the standard upload, for photos with their own endpoints. */
  upload?: (uri: string, mime?: string | null) => Promise<{ id: string }>;
}) {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [denied, setDenied] = useState(false);
  // A photo whose upload broke off (S10 follow-up): kept so "try again" carries on with the same
  // asset on the server instead of making the person take the picture again.
  const [stalled, setStalled] = useState<{ uri: string; mime: string | null | undefined } | null>(null);
  const pendingId = useRef<string | undefined>(undefined);

  async function send(photo: { uri: string; mime?: string | null }) {
    setBusy(true);
    try {
      const up = upload
        ? await upload(photo.uri, photo.mime)
        : await uploadPhoto(auth, photo.uri, purpose, photo.mime, { pendingId: pendingId.current, remember: (id) => { pendingId.current = id; } });
      pendingId.current = undefined;
      setStalled(null);
      onChange([...photos, { id: up.id, uri: photo.uri }]);
    } catch (e) {
      setError(e);
      setStalled({ uri: photo.uri, mime: photo.mime });
    } finally {
      setBusy(false);
    }
  }

  async function add(source: () => Promise<CaptureResult>) {
    setError(null);
    setDenied(false);
    const shot = await source();
    if (!shot.ok) {
      if (shot.reason === 'denied') setDenied(true);
      return;
    }
    pendingId.current = undefined;
    await send(shot.photo);
  }

  return (
    <View style={{ gap: 8 }}>
      <Text style={{ color: th.text, fontWeight: '600' }}>{label} ({photos.length}/{max})</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {photos.map((p, i) => (
          <View key={p.id} style={{ gap: 4 }}>
            <Image source={{ uri: p.uri }} accessibilityLabel={t('mobile.photos.thumb', { n: i + 1 })} style={{ width: 80, height: 80, borderRadius: 8 }} />
            <Button title={t('mobile.photos.remove')} variant="ghost" onPress={() => onChange(photos.filter((x) => x.id !== p.id))} />
          </View>
        ))}
      </View>
      {denied ? <Banner>{t('mobile.photos.denied')}</Banner> : null}
      {error ? <ErrorBanner error={error} /> : null}
      {busy ? <Muted>{t('mobile.photos.uploading')}</Muted> : null}
      {stalled && !busy ? (
        <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
          <Image source={{ uri: stalled.uri }} accessibilityLabel={t('mobile.photos.stalled')} style={{ width: 56, height: 56, borderRadius: 8, opacity: 0.6 }} />
          <View style={{ flex: 1 }}><Button title={t('mobile.photos.retry')} onPress={() => { setError(null); void send({ uri: stalled.uri, mime: stalled.mime }); }} testID="photo-retry" /></View>
          <Button title={t('mobile.photos.remove')} variant="ghost" onPress={() => { setStalled(null); setError(null); pendingId.current = undefined; }} />
        </View>
      ) : null}
      {photos.length < max ? (
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <View style={{ flex: 1 }}><Button title={t('mobile.photos.take')} variant="secondary" loading={busy} onPress={() => void add(takePhoto)} testID="photo-take" /></View>
          {cameraOnly ? null : <View style={{ flex: 1 }}><Button title={t('mobile.photos.choose')} variant="secondary" disabled={busy} onPress={() => void add(pickPhoto)} testID="photo-choose" /></View>}
        </View>
      ) : null}
    </View>
  );
}
