'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';

/** Staff check what technicians say about their training before it can show as "inspected". */
export function AdminCredentials() {
  const tt = useTranslations('technician.staff');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [note, setNote] = useState<Record<string, string>>({});
  const q = useQuery({ queryKey: ['admin', 'credentials'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/technicians/credentials', { params: { query: { status: 'reported' } } })) });
  const review = useMutation({
    mutationFn: async (v: { id: string; verdict: 'verify' | 'reject' }) => unwrap(await auth.client.POST('/v1/admin/technicians/credentials/{credential_id}/review', { params: { path: { credential_id: v.id } }, body: { verdict: v.verdict, note: note[v.id]?.trim() || null } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'credentials'] }),
  });
  return (
    <main className="space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{tt('title')}</h1>
      <p className="text-sm text-gray-600">{tt('hint')}</p>
      {q.isSuccess && q.data.items.length === 0 ? <p>{tt('empty')}</p> : null}
      <ul className="space-y-3">
        {q.data?.items.map((i) => (
          <li key={i.credential.id} className="space-y-2 rounded-lg border border-gray-200 p-3">
            <p className="font-semibold">{i.credential.title}{i.credential.issuer ? ` · ${i.credential.issuer}` : ''}</p>
            <p className="text-sm text-gray-600">{i.technician_name} · #{i.technician_code} · {tr(`technician.credentials.kinds.${i.credential.kind}`)}{i.credential.year ? ` · ${i.credential.year}` : ''}</p>
            <input aria-label={tt('note')} className="min-h-12 w-full rounded-lg border border-gray-300 px-3" maxLength={200} placeholder={tt('note')} value={note[i.credential.id] ?? ''} onChange={(e) => setNote({ ...note, [i.credential.id]: e.target.value })} />
            <div className="flex gap-2">
              <Button loading={review.isPending} onClick={() => review.mutate({ id: i.credential.id, verdict: 'verify' })}>{tt('verify')}</Button>
              <Button variant="secondary" loading={review.isPending} onClick={() => review.mutate({ id: i.credential.id, verdict: 'reject' })}>{tt('reject')}</Button>
            </div>
          </li>
        ))}
      </ul>
      {review.error ? <Alert kind="error">{tr(problemRef(review.error).key as never)}</Alert> : null}
    </main>
  );
}
