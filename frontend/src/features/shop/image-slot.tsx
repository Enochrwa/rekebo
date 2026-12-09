'use client';

import { ApiError } from '@rekebo/api-client';
import { useTranslations } from 'next-intl';
import { useId, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { uploadImage, type Purpose } from './images';
import type { UploadedMedia } from './wizard-state';

/** One photo slot: pick/take a photo → shrink on-device → upload → show the server's preview. */
export function ImageSlot({
  label, purpose, value, onChange, auth, square,
}: {
  label: string;
  purpose: Purpose;
  value: UploadedMedia | null;
  onChange: (m: UploadedMedia | null) => void;
  auth: Parameters<typeof uploadImage>[0];
  square?: boolean;
}) {
  const t = useTranslations();
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function pick(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const media = await uploadImage(auth, file, purpose);
      const v = media.variants;
      const preview = (v['w480'] ?? v['sq256'] ?? v['sq128'] ?? Object.values(v)[0])?.url ?? '';
      onChange({ id: media.id, previewUrl: preview });
    } catch (e) {
      const rejected = e instanceof ApiError && ['media.invalid_image', 'media.unsupported_type', 'media.malware', 'media.too_many_pixels'].includes(e.code);
      setError(rejected ? t('wizard.look.rejected') : t('wizard.look.failed'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <p className="text-sm font-medium text-gray-800">{label}</p>
      <div className={`flex items-center gap-3 ${square ? '' : 'flex-wrap'}`}>
        {value?.previewUrl ? (
          <img src={value.previewUrl} alt="" className={`${square ? 'size-20' : 'h-20 w-32'} rounded-lg border border-gray-200 object-cover`} />
        ) : (
          <div aria-hidden className={`${square ? 'size-20' : 'h-20 w-32'} rounded-lg border border-dashed border-gray-300 bg-gray-50`} />
        )}
        <div className="flex gap-2">
          <label htmlFor={id} className={`inline-flex min-h-12 cursor-pointer items-center rounded-lg border border-gray-300 bg-white px-4 text-sm font-semibold ${busy ? 'pointer-events-none opacity-50' : ''}`}>
            {busy ? t('wizard.look.uploading') : value ? t('wizard.look.replace') : t('wizard.look.add')}
          </label>
          <input id={id} type="file" accept="image/jpeg,image/png,image/webp,image/*" className="sr-only" disabled={busy} onChange={(e) => { void pick(e.target.files?.[0]); e.target.value = ''; }} />
          {value && !busy ? (
            <button type="button" className="min-h-12 px-2 text-sm text-danger underline" onClick={() => onChange(null)}>
              {t('wizard.look.remove')}
            </button>
          ) : null}
        </div>
      </div>
      {error ? <Alert kind="error">{error}</Alert> : null}
    </div>
  );
}
