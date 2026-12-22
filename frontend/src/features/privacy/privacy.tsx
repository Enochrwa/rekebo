'use client';

import { ApiError, unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { StepUpForm } from '@/features/auth/mfa';
import { problemRef } from '@/lib/api-errors';
import { publicApiUrl } from '@/lib/env';

const day = (iso: string | null | undefined) => (iso ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(iso)) : '');

/** "My data": download a copy, or ask to be erased (with a 14-day way back). */
export function PrivacyPage() {
  const tt = useTranslations('privacy');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const [typed, setTyped] = useState('');
  const key = ['me', 'privacy'];
  const q = useQuery({ queryKey: key, refetchInterval: (query) => (query.state.data?.export?.status === 'queued' ? 4000 : false), queryFn: async () => unwrap(await auth.client.GET('/v1/me/privacy')) });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const ask = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/me/data-export')), onSuccess: refresh });
  const erase = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/me/delete', { body: { confirm: 'DELETE' } })), onSuccess: () => { setConfirm(false); setTyped(''); return refresh(); } });
  const undo = useMutation({ mutationFn: async () => unwrap(await auth.client.DELETE('/v1/me/delete')), onSuccess: refresh });
  const download = useMutation({
    mutationFn: async (id: string) => {
      const token = await auth.getAccessToken();
      const r = await fetch(`${publicApiUrl()}/v1/me/data-export/${id}/download`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
      if (!r.ok) throw await (async () => { const body = (await r.json().catch(() => ({}))) as Record<string, unknown>; return new ApiError(r.status, String(body['code'] ?? 'unknown'), body); })();
      const url = URL.createObjectURL(await r.blob());
      const a = Object.assign(document.createElement('a'), { href: url, download: 'rekebo-my-data.json' });
      a.click();
      URL.revokeObjectURL(url);
    },
  });
  const d = q.data;
  const err = [ask.error, erase.error, undo.error, download.error, q.error].find(Boolean);
  const needsStepUp = !!err && problemRef(err).key === 'problems.mfa.step_up_required';
  return (
    <main className="mx-auto max-w-md space-y-6 p-6 pb-16">
      <h1 className="text-2xl font-bold">{tt('title')}</h1>
      <p className="text-sm text-gray-600">{tt('intro')}</p>

      <section className="space-y-2" aria-labelledby="exp-h">
        <h2 id="exp-h" className="text-lg font-semibold">{tt('export.title')}</h2>
        <p className="text-sm">{tt('export.hint')}</p>
        {d?.export?.status === 'queued' ? <p role="status">{tt('export.preparing')}</p> : null}
        {d?.export?.status === 'ready' ? (
          <div className="space-y-2">
            <p className="text-sm">{tt('export.ready', { date: day(d.export.expires_at) })}</p>
            <Button loading={download.isPending} onClick={() => download.mutate(d.export!.id)}>{tt('export.download')}</Button>
          </div>
        ) : null}
        {!d?.export || d.export.status === 'expired' || d.export.status === 'failed' ? <Button variant="secondary" loading={ask.isPending} onClick={() => ask.mutate()}>{tt('export.ask')}</Button> : null}
      </section>

      <section className="space-y-2" aria-labelledby="del-h">
        <h2 id="del-h" className="text-lg font-semibold">{tt('delete.title')}</h2>
        <p className="text-sm">{tt('delete.hint')}</p>
        {d?.deletion.status === 'pending' ? (
          <div className="space-y-2">
            <Alert kind="info">{tt('delete.pending', { date: day(d.deletion.scheduled_for) })}</Alert>
            <Button variant="secondary" loading={undo.isPending} onClick={() => undo.mutate()}>{tt('delete.undo')}</Button>
          </div>
        ) : d && d.deletion.blockers.length > 0 ? (
          <Alert kind="error">
            <p className="font-semibold">{tt('delete.blocked')}</p>
            <ul className="list-disc pl-5">{d.deletion.blockers.map((b) => <li key={b}>{tt(`delete.blockers.${b}`)}</li>)}</ul>
          </Alert>
        ) : confirm ? (
          <div className="space-y-2">
            <label className="block text-sm font-medium" htmlFor="del-word">{tt('delete.typeWord')}</label>
            <input id="del-word" className="min-h-12 w-full rounded-lg border border-gray-300 px-3" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
            <Button variant="danger" disabled={typed !== 'DELETE'} loading={erase.isPending} onClick={() => erase.mutate()}>{tt('delete.confirm')}</Button>
            <Button variant="ghost" onClick={() => setConfirm(false)}>{tr('common.cancel')}</Button>
          </div>
        ) : <Button variant="danger" onClick={() => setConfirm(true)}>{tt('delete.start')}</Button>}
      </section>
      {err ? <Alert kind="error">{tr(problemRef(err).key as never)}</Alert> : null}
      {needsStepUp ? <StepUpForm onDone={() => { ask.reset(); erase.reset(); download.reset(); }} /> : null}
    </main>
  );
}
