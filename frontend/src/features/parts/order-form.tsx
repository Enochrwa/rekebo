'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useRef, useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { input, label, Problem } from './common';

const whole = (v: string) => Number(v.replace(/\D/g, ''));

/** Ask the ticked suppliers, or (with none ticked) let the server pick up to five. */
export function OrderForm({ businessId, categoryId, modelId, partIds, defaultTitle, hint, onSent }: { businessId: string; categoryId: string; modelId: string | undefined; partIds: string[]; defaultTitle: string; hint: string; onSent: () => void }) {
  const t = useTranslations('partOrders');
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [title, setTitle] = useState<string | null>(null);
  const [quantity, setQuantity] = useState('1');
  const [maxPrice, setMaxPrice] = useState('');
  const [note, setNote] = useState('');
  // One key per exact request, so a retry never asks twice.
  const intent = useRef({ for: '', key: '' });
  const name = (title ?? defaultTitle).slice(0, 120);
  const send = useMutation({
    mutationFn: async () => {
      const body = {
        category_id: categoryId,
        ...(modelId ? { model_id: modelId } : {}),
        title: name.trim(),
        quantity: whole(quantity),
        ...(whole(maxPrice) ? { max_price: whole(maxPrice) } : {}),
        note: note.trim(),
        part_ids: partIds,
      };
      const what = JSON.stringify(body);
      if (intent.current.for !== what) intent.current = { for: what, key: crypto.randomUUID() };
      return unwrap(await auth.client.POST('/v1/businesses/{business_id}/part-orders', { params: { path: { business_id: businessId }, header: { 'Idempotency-Key': intent.current.key } as never, query: { lang } }, body }));
    },
    onSuccess: () => {
      intent.current = { for: '', key: '' };
      void qc.invalidateQueries({ queryKey: ['biz', businessId, 'part-orders'] });
      onSent();
    },
  });
  const ready = !!categoryId && name.trim().length >= 3 && whole(quantity) >= 1 && whole(quantity) <= 20;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ready) send.mutate();
  };
  return (
    <form onSubmit={submit} className="space-y-3 rounded-lg border border-teal-600 p-3" aria-label={t('new')}>
      <h2 className="font-semibold">{t('new')}</h2>
      <p className="text-sm text-gray-600">{hint}</p>
      {categoryId ? null : <p className="text-sm text-gray-600">{t('needCategory')}</p>}
      <label className={label}>{t('what')}<input className={input} value={name} maxLength={120} onChange={(e) => setTitle(e.target.value)} /></label>
      <label className={label}>{t('quantity')}<input className={input} inputMode="numeric" value={quantity} maxLength={2} onChange={(e) => setQuantity(e.target.value)} /></label>
      <label className={label}>{t('maxPrice')}<input className={input} inputMode="numeric" value={maxPrice} maxLength={10} onChange={(e) => setMaxPrice(e.target.value)} /></label>
      <label className={label}>{t('note')}<input className={input} value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} /></label>
      <Button type="submit" disabled={!ready} loading={send.isPending}>{t('send')}</Button>
      <Problem error={send.error} />
      {send.data ? (
        <Alert kind="success">
          {t('sent', { count: send.data.lines.length })} <Link className="underline" href={`/shop/${businessId}/part-orders`}>{t('viewRequests')}</Link>
        </Alert>
      ) : null}
    </form>
  );
}
