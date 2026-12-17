'use client';

import { ApiError, type AuthManager } from '@rekebo/api-client';
import { useTranslations } from 'next-intl';
import { useId, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { uploadImage, type Purpose, type Uploaded } from '@/features/shop/images';
import { pickVariant } from '@/lib/format';

export interface Photo { id: string; previewUrl: string }

/** Several photos: pick or take → shrink on-device → upload with the given purpose → thumbnails. */
export function MultiPhoto({ auth, purpose, value, onChange, max, capture, label, hint, upload }: {
  auth: AuthManager; purpose: Purpose; value: Photo[]; onChange: (v: Photo[]) => void;
  max: number; capture?: boolean; label: string; hint?: string;
  /** Overrides the signed-in upload, e.g. for a guest holding only a phone-verified token. */
  upload?: (file: File) => Promise<Uploaded>;
}) {
  const t = useTranslations();
  const id = useId();
  const [busy, setBusy] = useState(0);
  const [error, setError] = useState<string | null>(null);

  async function add(files: FileList | null) {
    if (!files?.length) return;
    const room = max - value.length;
    const picked = Array.from(files).slice(0, Math.max(0, room));
    setError(null);
    setBusy(picked.length);
    const next = [...value];
    for (const f of picked) {
      try {
        const m = upload ? await upload(f) : await uploadImage(auth, f, purpose);
        next.push({ id: m.id, previewUrl: pickVariant(m.variants, ['w480', 'sq256', 'sq128'])?.url ?? '' });
        onChange([...next]);
      } catch (e) {
        setError(e instanceof ApiError && e.code.startsWith('media.') ? t('photos.rejected') : t('photos.failed'));
      } finally {
        setBusy((b) => b - 1);
      }
    }
  }

  return (
    <div className="space-y-2">
      <p className="text-sm font-medium text-gray-800">{label} <span className="text-gray-500">({value.length}/{max})</span></p>
      {hint ? <p className="text-sm text-gray-600">{hint}</p> : null}
      <ul className="flex flex-wrap gap-2">
        {value.map((p, i) => (
          <li key={p.id} className="relative">
            {p.previewUrl ? <img src={p.previewUrl} alt="" className="size-20 rounded-lg border border-gray-200 object-cover" /> : <div className="size-20 rounded-lg bg-gray-100" />}
            <button type="button" aria-label={t('photos.removeN', { n: i + 1 })} onClick={() => onChange(value.filter((x) => x.id !== p.id))} className="absolute -right-2 -top-2 grid size-8 place-items-center rounded-full bg-danger text-white">×</button>
          </li>
        ))}
        {busy > 0 ? <li aria-hidden className="grid size-20 place-items-center rounded-lg border border-dashed border-gray-300 text-xs text-gray-600">…</li> : null}
      </ul>
      {value.length < max ? (
        <>
          <label htmlFor={id} className={`inline-flex min-h-12 cursor-pointer items-center rounded-lg border border-gray-300 bg-white px-4 text-sm font-semibold ${busy ? 'pointer-events-none opacity-50' : ''}`}>
            {busy ? t('photos.uploading') : capture ? t('photos.take') : t('photos.add')}
          </label>
          <input id={id} type="file" accept="image/*" multiple={!capture} {...(capture ? { capture: 'environment' as const } : {})} className="sr-only" disabled={busy > 0} onChange={(e) => { void add(e.target.files); e.target.value = ''; }} />
        </>
      ) : null}
      {error ? <Alert kind="error">{error}</Alert> : null}
    </div>
  );
}
