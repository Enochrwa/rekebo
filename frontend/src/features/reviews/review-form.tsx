'use client';

import { unwrap, type ApiClient } from '@rekebo/api-client';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import type { Ticket } from '@/features/tickets/lib';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';

export function Stars({ value, onChange, label }: { value: number; onChange?: (n: number) => void; label: string }) {
  const tt = useTranslations('reviews');
  return (
    <div role={onChange ? 'radiogroup' : 'img'} aria-label={label} className="flex gap-1">
      {[1, 2, 3, 4, 5].map((n) => (
        onChange ? (
          <button key={n} type="button" role="radio" aria-checked={value === n} aria-label={tt('stars', { n })} onClick={() => onChange(n)} className={`grid size-12 place-items-center rounded-lg text-2xl ${n <= value ? 'bg-amber-100 text-amber-600' : 'bg-gray-100 text-gray-400'}`}>★</button>
        ) : <span key={n} aria-hidden className={n <= value ? 'text-amber-500' : 'text-gray-300'}>★</span>
      ))}
    </div>
  );
}

/** Shown on a collected repair: a form when the gate is open, otherwise the one reason it is not. */
export function ReviewForm({ ticket, requestId, getClient, headers, ensureGuest }: {
  ticket: Ticket; requestId: string; getClient: () => ApiClient; headers: () => Record<string, string>; ensureGuest: (run: () => void) => void;
}) {
  const tt = useTranslations('reviews');
  const tr = useTranslations();
  const qc = useQueryClient();
  const [rating, setRating] = useState(0);
  const [body, setBody] = useState('');
  const send = useMutation({
    mutationFn: async () => unwrap(await getClient().POST('/v1/reviews', { params: { header: headers() as never }, body: { ticket_id: ticket.id, rating, body: body.trim() || null, lang: apiLang() } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['ticket', requestId] }),
  });
  if (ticket.review) {
    return (
      <section aria-labelledby="mine-h" className="space-y-1 rounded-lg bg-gray-50 p-3">
        <h3 id="mine-h" className="font-semibold">{tt('mine')}</h3>
        <Stars value={ticket.review.rating} label={tt('stars', { n: ticket.review.rating })} />
        {ticket.review.body ? <p className="whitespace-pre-wrap text-sm">{ticket.review.body}</p> : null}
        {ticket.review.reply_text ? <p className="rounded bg-white p-2 text-sm"><strong>{tt('replyLabel')}:</strong> {ticket.review.reply_text}</p> : null}
        <p className="text-xs text-gray-600">{tt('thanks')}</p>
      </section>
    );
  }
  if (!ticket.can_review) return ticket.review_blocker ? <p className="text-sm text-gray-600">{tt(`blocker.${ticket.review_blocker.replace('review.', '')}` as never)}</p> : null;
  return (
    <section aria-labelledby="write-h" className="space-y-3">
      <h3 id="write-h" className="text-lg font-semibold">{tt('write')}</h3>
      <Stars value={rating} onChange={setRating} label={tt('rating')} />
      <label className="block text-sm font-medium" htmlFor="rv-body">{tt('body')}</label>
      <textarea id="rv-body" value={body} maxLength={600} rows={3} onChange={(e) => setBody(e.target.value)} className="w-full rounded-lg border border-gray-300 p-3" />
      <Button disabled={rating === 0} loading={send.isPending} onClick={() => ensureGuest(() => send.mutate())}>{tt('send')}</Button>
      {send.error ? <Alert kind="error">{tr(problemRef(send.error).key as never)}</Alert> : null}
    </section>
  );
}
