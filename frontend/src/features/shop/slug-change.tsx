'use client';

import { ApiError, messageFor, unwrap } from '@rekebo/api-client';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { siteUrl } from '@/lib/env';
import { SLUG_RE, slugErrorKey } from './slug';

/** The one free change of the shop link (owner only, while nothing is printed). */
export function SlugChange({ businessId, current }: { businessId: string; current: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [slug, setSlug] = useState('');
  const [done, setDone] = useState(false);

  const change = useMutation({
    mutationFn: async () =>
      unwrap(await auth.client.POST('/v1/businesses/{business_id}/slug', { params: { path: { business_id: businessId } }, body: { slug } })),
    onSuccess: async () => {
      setDone(true);
      setOpen(false);
      await qc.invalidateQueries({ queryKey: ['biz', businessId] });
    },
  });

  const localInvalid = slug.length > 0 && (slug.length < 3 || slug.length > 32 || !SLUG_RE.test(slug));
  const error = change.error;
  const message =
    error instanceof ApiError && error.code === 'business.slug_locked' ? t('shop.slug.locked')
    : error instanceof ApiError && error.code === 'business.slug_taken' ? t('shop.slug.slugTaken')
    : error instanceof ApiError && error.fieldErrors.some((f) => f.field === 'slug') ? t(slugErrorKey(error.fieldErrors.find((f) => f.field === 'slug')!.code))
    : error ? t(messageFor(error).key) : null;

  function submit(e: FormEvent) {
    e.preventDefault();
    change.mutate();
  }

  return (
    <section aria-labelledby="slug-h" className="space-y-3">
      <h2 id="slug-h" className="text-lg font-semibold">{t('shop.slug.title')}</h2>
      {done ? <Alert kind="success">{t('shop.slug.changed')}</Alert> : null}
      {!open ? (
        <Button variant="secondary" onClick={() => { setOpen(true); setDone(false); change.reset(); }}>{t('shop.slug.change')}</Button>
      ) : (
        <form onSubmit={submit} className="space-y-3 rounded-lg border border-gray-200 p-3" noValidate>
          <p className="text-sm text-gray-600">{t('shop.slug.changeHint')}</p>
          <p className="break-all font-mono text-sm text-gray-600">{siteUrl()}/{current}</p>
          <Field label={t('shop.slug.new')} autoCapitalize="none" autoCorrect="off" spellCheck={false} maxLength={32} value={slug} onChange={(e) => setSlug(e.target.value.toLowerCase().replace(/\s+/g, '-'))} error={localInvalid ? t(slugErrorKey(slug.length < 3 || slug.length > 32 ? 'slug.length' : 'slug.format')) : message} />
          <div className="flex gap-2">
            <Button type="submit" loading={change.isPending} disabled={!slug || localInvalid}>{t('shop.slug.save')}</Button>
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>{t('wizard.back')}</Button>
          </div>
        </form>
      )}
    </section>
  );
}
