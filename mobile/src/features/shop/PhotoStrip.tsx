import { useState } from 'react';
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

  async function add(source: () => Promise<CaptureResult>) {
    setError(null);
    setDenied(false);
    const shot = await source();
    if (!shot.ok) {
      if (shot.reason === 'denied') setDenied(true);
      return;
    }
    setBusy(true);
    try {
      const up = upload ? await upload(shot.photo.uri, shot.photo.mime) : await uploadPhoto(auth, shot.photo.uri, purpose, shot.photo.mime);
      onChange([...photos, { id: up.id, uri: shot.photo.uri }]);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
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
      {photos.length < max ? (
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <View style={{ flex: 1 }}><Button title={t('mobile.photos.take')} variant="secondary" loading={busy} onPress={() => void add(takePhoto)} testID="photo-take" /></View>
          {cameraOnly ? null : <View style={{ flex: 1 }}><Button title={t('mobile.photos.choose')} variant="secondary" disabled={busy} onPress={() => void add(pickPhoto)} testID="photo-choose" /></View>}
        </View>
      ) : null}
    </View>
  );
}
