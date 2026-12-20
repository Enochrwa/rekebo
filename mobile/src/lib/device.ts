import * as ImagePicker from 'expo-image-picker';
import * as Location from 'expo-location';
import type { Coords } from './search';

export type PositionResult =
  | { ok: true; coords: Coords; accuracyM: number | null }
  | { ok: false; reason: 'denied' | 'unavailable' };

/** Ask for location only when the user taps; a refusal is a normal outcome, never an error screen. */
export async function getPosition(): Promise<PositionResult> {
  try {
    const perm = await Location.requestForegroundPermissionsAsync();
    if (!perm.granted) return { ok: false, reason: 'denied' };
    const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
    return { ok: true, coords: { lat: pos.coords.latitude, lng: pos.coords.longitude }, accuracyM: pos.coords.accuracy ?? null };
  } catch {
    return { ok: false, reason: 'unavailable' };
  }
}

export interface CapturedPhoto {
  uri: string;
  mime: string | null;
}

export type CaptureResult = { ok: true; photo: CapturedPhoto } | { ok: false; reason: 'denied' | 'cancelled' | 'unavailable' };

const OPTIONS: ImagePicker.ImagePickerOptions = { mediaTypes: ['images'], quality: 0.6, exif: false, allowsEditing: false };

/** The picker's own quality is only a first pass; `lib/media` resizes and re-encodes again before upload.
 * Camera first (evidence must be taken on the spot); the gallery is for shop owners' own item photos. */
export async function takePhoto(): Promise<CaptureResult> {
  return capture(async () => {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return 'denied';
    return ImagePicker.launchCameraAsync(OPTIONS);
  });
}

export async function pickPhoto(): Promise<CaptureResult> {
  return capture(async () => {
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) return 'denied';
    return ImagePicker.launchImageLibraryAsync(OPTIONS);
  });
}

async function capture(run: () => Promise<ImagePicker.ImagePickerResult | 'denied'>): Promise<CaptureResult> {
  try {
    const res = await run();
    if (res === 'denied') return { ok: false, reason: 'denied' };
    const asset = res.canceled ? undefined : res.assets[0];
    return asset ? { ok: true, photo: { uri: asset.uri, mime: asset.mimeType ?? null } } : { ok: false, reason: 'cancelled' };
  } catch {
    return { ok: false, reason: 'unavailable' };
  }
}
