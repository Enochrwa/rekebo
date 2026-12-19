'use client';

import { useMutation } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { problemRef } from '@/lib/api-errors';
import { CUSTOMER_REASONS, CUSTOMER_WANTS, SHOP_REASONS, SHOP_WANTS, type Dispute } from './lib';

const select = 'min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3 text-base';

/** "Open a case": the reasons offered depend on which side is asking. */
export function OpenForm({ side, open, onOpened }: { side: 'customer' | 'shop'; open: (body: { reason: string; wanted: string; description: string }) => Promise<Dispute>; onOpened: (d: Dispute) => void }) {
  const tt = useTranslations('disputes');
  const tr = useTranslations();
  const reasons = side === 'customer' ? CUSTOMER_REASONS : SHOP_REASONS;
  const wants = side === 'customer' ? CUSTOMER_WANTS : SHOP_WANTS;
  const [reason, setReason] = useState<string>(reasons[0]);
  const [wanted, setWanted] = useState<string>(wants[0]);
  const [description, setDescription] = useState('');
  const send = useMutation({ mutationFn: () => open({ reason, wanted, description: description.trim() }), onSuccess: onOpened });
  return (
    <div className="space-y-3">
      <p className="text-sm text-gray-600">{tt('intro')}</p>
      <label className="block space-y-1 text-sm font-medium">{tt('form.reason')}
        <select className={select} value={reason} onChange={(e) => setReason(e.target.value)}>{reasons.map((r) => <option key={r} value={r}>{tt(`reasons.${r}`)}</option>)}</select>
      </label>
      <label className="block space-y-1 text-sm font-medium">{tt('form.wanted')}
        <select className={select} value={wanted} onChange={(e) => setWanted(e.target.value)}>{wants.map((w) => <option key={w} value={w}>{tt(`wants.${w}`)}</option>)}</select>
      </label>
      <label className="block space-y-1 text-sm font-medium">{tt('form.description')}
        <textarea className="min-h-28 w-full rounded-lg border border-gray-300 p-3 text-base" maxLength={800} value={description} onChange={(e) => setDescription(e.target.value)} />
        <span className="block text-xs font-normal text-gray-600">{tt('form.hint')}</span>
      </label>
      <Button disabled={description.trim().length < 10} loading={send.isPending} onClick={() => send.mutate()}>{tt('form.submit')}</Button>
      {send.error ? <Alert kind="error">{tr(problemRef(send.error).key as never)}</Alert> : null}
    </div>
  );
}
