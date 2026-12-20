'use client';

import { unwrap, type ApiClient } from '@rekebo/api-client';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { apiLang } from '@/lib/public-client';
import { CaseView, unwrapDispute } from './case-view';
import { loose, type CaseApi, type DisputeSummary } from './lib';
import { OpenForm } from './open-form';

/** On a repair the customer can reach (signed in, or a phone proved with a code): "Report a problem". */
export function CustomerDispute({ ticketId, getClient, headers, ensureGuest }: {
  ticketId: string; getClient: () => ApiClient; headers: () => Record<string, string>; ensureGuest: (run: () => void) => void;
}) {
  const tt = useTranslations('disputes');
  const qc = useQueryClient();
  const [active, setActive] = useState(false);
  const [openCase, setOpenCase] = useState<string | null>(null);
  const [form, setForm] = useState(false);
  const header = () => ({ header: headers() });
  const list = useQuery({
    queryKey: ['ticket-disputes', ticketId],
    enabled: active,
    queryFn: async () => unwrap(await loose(getClient()).GET('/v1/me/tickets/{ticket_id}/disputes', { params: { path: { ticket_id: ticketId }, ...header() } })) as DisputeSummary[],
  });
  const api = (id: string): CaseApi => ({
    load: async () => unwrapDispute(await loose(getClient()).GET('/v1/me/disputes/{dispute_id}', { params: { path: { dispute_id: id }, ...header() } }) as never),
    act: async (action, body) => unwrapDispute(await loose(getClient()).POST(`/v1/me/disputes/{dispute_id}/${action}`, { params: { path: { dispute_id: id }, ...header() }, ...(body ? { body } : {}) }) as never),
  });
  if (!active) {
    return <Button variant="ghost" onClick={() => ensureGuest(() => setActive(true))}>{tt('report')}</Button>;
  }
  if (openCase) {
    return (
      <div className="space-y-2 rounded-lg border border-gray-200 p-3">
        <Button variant="ghost" onClick={() => setOpenCase(null)}>← {tt('back')}</Button>
        <CaseView queryKey={['dispute', openCase]} api={api(openCase)} />
      </div>
    );
  }
  const items = list.data ?? [];
  const hasOpen = items.some((d) => d.status === 'open' || d.status === 'in_mediation' || d.status === 'proposed');
  return (
    <section aria-labelledby="disp-h" className="space-y-3 rounded-lg border border-gray-200 p-3">
      <h3 id="disp-h" className="font-semibold">{tt('title')}</h3>
      <ul className="space-y-2">
        {items.map((d) => (
          <li key={d.id}>
            <button type="button" className="flex min-h-12 w-full items-center justify-between rounded-lg bg-gray-50 px-3 text-left" onClick={() => setOpenCase(d.id)}>
              <span>#{d.public_code} · {tt(`status.${d.status}`)}</span>{d.needs_my_answer ? <span aria-label={tt('needsAnswer')}>●</span> : null}
            </button>
          </li>
        ))}
      </ul>
      {!hasOpen && !form ? <Button variant="secondary" onClick={() => setForm(true)}>{tt('form.start')}</Button> : null}
      {form && !hasOpen ? (
        <OpenForm
          side="customer"
          open={async (body) => unwrapDispute(await loose(getClient()).POST('/v1/me/tickets/{ticket_id}/dispute', { params: { path: { ticket_id: ticketId }, query: { lang: apiLang() }, ...header() }, body }) as never)}
          onOpened={(d) => { setForm(false); setOpenCase(d.id); void qc.invalidateQueries({ queryKey: ['ticket-disputes', ticketId] }); }}
        />
      ) : null}
    </section>
  );
}
