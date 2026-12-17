'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import type { QuickReplies } from './api';

/** A shop's own canned answers (up to ten), managed where they are used. */
export function SavedReplies({ businessId, saved }: { businessId: string; saved: QuickReplies['saved'] }) {
  const t = useTranslations('chat.saved');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [body, setBody] = useState('');
  const refresh = () => qc.invalidateQueries({ queryKey: ['chat', `shop:${businessId}`, 'quick-replies'] });
  const add = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/conversations/saved-replies', { params: { path: { business_id: businessId } }, body: { body: body.trim() } })),
    onSuccess: () => { setBody(''); return refresh(); },
  });
  const remove = useMutation({
    mutationFn: async (reply_id: string) => { await auth.client.DELETE('/v1/businesses/{business_id}/conversations/saved-replies/{reply_id}', { params: { path: { business_id: businessId, reply_id } } }); },
    onSuccess: refresh,
  });
  const failed = add.isError ? problemRef(add.error) : null;
  return (
    <div className="space-y-2 text-sm">
      <button type="button" className="min-h-12 font-semibold underline" aria-expanded={open} onClick={() => setOpen(!open)}>{t('manage')}</button>
      {open ? (
        <div className="space-y-2 rounded-lg border border-gray-200 p-3">
          <ul className="space-y-1">
            {saved.map((r) => (
              <li key={r.id} className="flex items-center justify-between gap-2">
                <span>{r.body}</span>
                <button type="button" className="min-h-12 underline" aria-label={t('removeNamed', { text: r.body })} onClick={() => remove.mutate(r.id)}>{t('remove')}</button>
              </li>
            ))}
          </ul>
          <label className="block space-y-1">
            {t('new')}
            <input className="min-h-12 w-full rounded-lg border border-gray-300 px-3" maxLength={200} value={body} onChange={(e) => setBody(e.target.value)} />
          </label>
          {failed ? <Alert kind="error">{tr(failed.key, failed.values)}</Alert> : null}
          <Button variant="secondary" disabled={body.trim().length < 2} loading={add.isPending} onClick={() => add.mutate()}>{t('add')}</Button>
        </div>
      ) : null}
    </div>
  );
}
