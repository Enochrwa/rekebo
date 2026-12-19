'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState, type ReactNode } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { problemRef } from '@/lib/api-errors';
import { money } from '@/features/quotes/lib';
import { dayLabel, timeLabel, type CaseAction, type CaseApi, type Dispute } from './lib';

const area = 'min-h-24 w-full rounded-lg border border-gray-300 bg-white p-3 text-base';

function Evidence({ d }: { d: Dispute }) {
  const tt = useTranslations('disputes.evidence');
  const b = d.bundle;
  return (
    <details className="rounded-lg border border-gray-200 p-3">
      <summary className="min-h-12 cursor-pointer font-semibold leading-[3rem]">{tt('title')}</summary>
      <dl className="space-y-1 pt-2 text-sm">
        <div><dt className="inline font-medium">{tt('repair')}: </dt><dd className="inline">{b.shop_name} · {b.item} · #{b.ticket_code}</dd></div>
        <div><dt className="inline font-medium">{tt('total')}: </dt><dd className="inline">{money(b.total_amount, b.currency)}</dd></div>
        <div><dt className="inline font-medium">{tt('warranty')}: </dt><dd className="inline">{tt('days', { n: b.warranty_days })}</dd></div>
        {b.collected_at ? <div><dt className="inline font-medium">{tt('collected')}: </dt><dd className="inline">{dayLabel(b.collected_at)}</dd></div> : null}
        {b.evidence.map((e) => <div key={e.stage}>{tt('photos', { count: e.count, stage: e.stage })}</div>)}
        {b.device_code ? <div>{tt('device', { code: b.device_code })}</div> : null}
        <div className="break-all text-xs text-gray-600">{tt('fingerprint')}: {b.quote_sha256 ? b.quote_sha256.slice(0, 16) : '—'} · {b.sha256.slice(0, 16)}</div>
        <p className="text-xs text-gray-600">{tt('frozen')}</p>
      </dl>
    </details>
  );
}

export function CaseTimeline({ d }: { d: Dispute }) {
  const tt = useTranslations('disputes');
  return (
    <ol className="space-y-2" aria-label={tt('timeline')}>
      {d.events.map((e) => (
        <li key={e.id} className={`rounded-lg p-3 text-sm ${e.visibility === 'staff' ? 'border border-dashed border-amber-500 bg-amber-50' : e.mine ? 'bg-teal-50' : 'bg-gray-50'}`}>
          <p className="text-xs text-gray-600">
            {tt(`actor.${e.actor_kind}`)} · {tt(`events.${e.kind}`)} · {timeLabel(e.created_at)}{e.visibility === 'staff' ? ` · ${tt('staff.private')}` : ''}
          </p>
          {e.body ? <p className="whitespace-pre-wrap">{e.body}</p> : null}
        </li>
      ))}
    </ol>
  );
}

/** One case, whoever is looking: the buttons shown are exactly the ones the API says are allowed. */
export function CaseView({ queryKey, api, extra }: { queryKey: unknown[]; api: CaseApi; extra?: (d: Dispute) => ReactNode }) {
  const tt = useTranslations('disputes');
  const tr = useTranslations();
  const qc = useQueryClient();
  const [text, setText] = useState('');
  const q = useQuery({ queryKey, queryFn: api.load, refetchInterval: 30_000 });
  const act = useMutation({
    mutationFn: async (v: { action: CaseAction; body?: Record<string, unknown> }) => api.act(v.action, v.body),
    onSuccess: (data) => { qc.setQueryData(queryKey, data); setText(''); },
  });
  const d = q.data;
  if (q.isError) return <Alert kind="error">{tr(problemRef(q.error).key as never)}</Alert>;
  if (!d) return <p role="status">{tt('loading')}</p>;
  const closed = d.status === 'resolved' || d.status === 'withdrawn';
  return (
    <section className="space-y-4" aria-labelledby="case-h">
      <div className="space-y-1">
        <h2 id="case-h" className="text-xl font-bold">{tt('case', { code: d.public_code })}</h2>
        <p className="text-sm text-gray-600">{tt(`openedBy.${d.opened_by}`)} · {tt(`reasons.${d.reason}`)} · {tt(`wants.${d.wanted}`)}</p>
        <p className="font-semibold" aria-live="polite">{tt(`status.${d.status}`)}{d.outcome ? ` · ${tt(`outcome.${d.outcome}`)}` : ''}</p>
        {!closed ? <p className={`text-sm ${d.overdue ? 'font-semibold text-danger' : 'text-gray-600'}`}>{d.overdue ? tt('overdue') : tt('due', { date: dayLabel(d.due_at) })}</p> : null}
        {d.needs_my_answer ? <p className="rounded bg-amber-50 p-2 text-sm font-semibold">{tt('needsAnswer')}</p> : null}
      </div>
      <p className="whitespace-pre-wrap rounded-lg border border-gray-200 p-3 text-sm">{d.description}</p>
      <Evidence d={d} />

      {d.proposal_outcome ? (
        <div className="space-y-2 rounded-lg border border-teal-600 p-3">
          <h3 className="font-semibold">{tt('proposal.title')}: {tt(`outcome.${d.proposal_outcome}`)}</h3>
          <p className="whitespace-pre-wrap text-sm">{d.proposal_note}</p>
          {d.can_answer_proposal ? (
            <div className="flex gap-2">
              <Button loading={act.isPending} onClick={() => act.mutate({ action: 'proposal', body: { accept: true } })}>{tt('proposal.accept')}</Button>
              <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate({ action: 'proposal', body: { accept: false } })}>{tt('proposal.decline')}</Button>
            </div>
          ) : d.status === 'proposed' ? <p className="text-sm text-gray-600">{tt('proposal.waiting')}</p> : null}
        </div>
      ) : null}
      {d.resolution_note && d.status === 'resolved' ? <Alert kind="success">{d.resolution_note}</Alert> : null}

      <CaseTimeline d={d} />

      {d.can_respond || d.can_message ? (
        <div className="space-y-2">
          <label className="block text-sm font-medium" htmlFor="case-text">{d.can_respond ? tt('respond.label') : tt('message.label')}</label>
          <textarea id="case-text" className={area} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
          <Button disabled={text.trim().length < 2} loading={act.isPending} onClick={() => act.mutate({ action: d.can_respond ? 'respond' : 'messages', body: { body: text.trim() } })}>{tt('send')}</Button>
        </div>
      ) : null}
      {d.can_request_mediation ? <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate({ action: 'mediation' })}>{tt('mediation')}</Button> : null}
      {d.can_withdraw ? <Button variant="ghost" loading={act.isPending} onClick={() => act.mutate({ action: 'withdraw' })}>{tt('withdraw')}</Button> : null}
      {extra ? extra(d) : null}
      {act.error ? <Alert kind="error">{tr(problemRef(act.error).key as never)}</Alert> : null}
    </section>
  );
}

export const unwrapDispute = (r: Parameters<typeof unwrap>[0]): Dispute => unwrap(r) as Dispute;
