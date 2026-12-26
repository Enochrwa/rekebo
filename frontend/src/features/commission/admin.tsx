'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { rate, thisMonth } from './lib';
import { INPUT, Problem, download } from './shop';

type Review = components['schemas']['CommissionReviewOut'];
const KEY = ['admin', 'commission'];

function Gate() {
  const tt = useTranslations('commission.gate');
  const auth = useAuthManager();
  const gate = useQuery({ queryKey: [...KEY, 'gate'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/stage-gate')) });
  const v = gate.data;
  return (
    <section aria-labelledby="gate-h" className="space-y-2">
      <h2 id="gate-h" className="font-semibold">{tt('title')}</h2>
      <Problem error={gate.error} />
      {v ? <p className="text-sm">{tt(v.passed ? 'passed' : 'notPassed')}</p> : null}
      <ul className="space-y-1">
        {v?.checks.map((c) => (
          <li key={c.key} className="flex items-start justify-between gap-3 rounded-lg border border-gray-200 p-3 text-sm">
            <span>
              {tt(`check.${c.key}` as never)}
              {c.sample !== null ? <span className="block text-gray-600">{tt('value', { value: c.value === null ? '–' : `${c.value}%`, sample: c.sample })}</span> : null}
            </span>
            <span className={c.status === 'pass' ? 'font-semibold text-teal-800' : c.status === 'fail' ? 'font-semibold text-red-700' : 'font-semibold text-gray-600'}>{tt(`status.${c.status}`)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function ReviewItem({ r }: { r: Review }) {
  const tt = useTranslations('commission');
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [note, setNote] = useState('');
  const [ref, setRef] = useState('');
  const path = { review_id: r.id };
  const act = useMutation({
    mutationFn: async (run: () => Promise<unknown>) => run(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin'] }),
  });
  const decide = (outcome: 'upheld' | 'rejected') =>
    act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/commission/reviews/{review_id}/decide', { params: { path }, body: { outcome, note: note.trim() } })));
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3 text-sm">
      <p className="font-semibold">{r.business_name} · {tt(`reason.${r.reason}`)}</p>
      <p>{r.note}</p>
      <p>{tt(`status.${r.status}`)} · {tt('taken', { amount: money(r.charged, 'RWF') })}</p>
      <Problem error={act.error} />
      {r.status === 'open' ? (
        <>
          <label className="block font-medium">{tt('admin.decisionNote')}
            <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} className={INPUT} />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button loading={act.isPending} disabled={note.trim().length < 3} onClick={() => decide('upheld')}>{tt('admin.uphold')}</Button>
            <Button variant="secondary" loading={act.isPending} disabled={note.trim().length < 3} onClick={() => decide('rejected')}>{tt('admin.reject')}</Button>
          </div>
        </>
      ) : null}
      {r.owed > 0 ? (
        <>
          <p className="font-semibold">{tt('admin.owed', { amount: money(r.owed, 'RWF') })}</p>
          <p className="text-gray-600">{tt('admin.rebateHelp')}</p>
          <label className="block font-medium">{tt('admin.providerRef')}
            <input value={ref} maxLength={40} onChange={(e) => setRef(e.target.value.replace(/[^A-Za-z0-9._-]/g, ''))} className={INPUT} />
          </label>
          <Button variant="secondary" loading={act.isPending} disabled={ref.length < 4} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/billing/commission/reviews/{review_id}/rebate', { params: { path }, body: { provider_ref: ref } })))}>{tt('admin.record')}</Button>
        </>
      ) : null}
    </li>
  );
}

export function AdminCommission() {
  const tt = useTranslations('commission');
  const auth = useAuthManager();
  const [month, setMonth] = useState(thisMonth);
  const query = { month };
  const report = useQuery({
    queryKey: [...KEY, 'report', month],
    enabled: /^\d{4}-\d{2}$/.test(month),
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/commission', { params: { query } })),
  });
  const reviews = useQuery({ queryKey: [...KEY, 'reviews'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/commission/reviews')) });
  const audit = useQuery({ queryKey: [...KEY, 'audit'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/billing/commission/audit')) });
  const csv = useMutation({
    mutationFn: async () => {
      const out = unwrap(await auth.client.GET('/v1/admin/billing/commission/export', { params: { query } }));
      download(out.filename, out.csv);
    },
  });
  const v = report.data;
  return (
    <main className="space-y-6 p-6">
      <h1 className="text-xl font-bold">{tt('admin.title')}</h1>
      <Gate />
      <section className="space-y-2">
        <h2 className="font-semibold">{tt('title')}</h2>
        {v ? <p className="text-sm">{v.enabled ? tt('admin.on', { rate: rate(v.rate_bps) }) : tt('admin.off')}</p> : null}
        <label className="block text-sm font-medium">{tt('month')}
          <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} className={INPUT} />
        </label>
        <Problem error={report.error ?? csv.error} />
        {v ? (
          <dl className="grid grid-cols-3 gap-2 text-sm">
            <div><dt className="text-gray-600">{tt('admin.released')}</dt><dd className="font-semibold">{money(v.totals.gross, 'RWF')}</dd></div>
            <div><dt className="text-gray-600">{tt('admin.earned')}</dt><dd className="font-semibold">{money(v.totals.commission, 'RWF')}</dd></div>
            <div><dt className="text-gray-600">{tt('returned')}</dt><dd className="font-semibold">{money(v.totals.rebated, 'RWF')}</dd></div>
          </dl>
        ) : null}
        <ul className="space-y-1 text-sm">
          {v?.shops.map((s) => <li key={s.business_id} className="rounded-lg border border-gray-200 p-3">{s.business_name} · {money(s.gross, 'RWF')} · {money(s.commission, 'RWF')}</li>)}
        </ul>
        <Button variant="secondary" loading={csv.isPending} onClick={() => csv.mutate()}>{tt('download')}</Button>
      </section>
      <section className="space-y-2">
        <h2 className="font-semibold">{tt('admin.reviews')}</h2>
        <Problem error={reviews.error} />
        {reviews.data?.length === 0 ? <p className="text-sm text-gray-600">{tt('admin.noReviews')}</p> : null}
        <ul className="space-y-2">{reviews.data?.map((r) => <ReviewItem key={r.id} r={r} />)}</ul>
      </section>
      <section className="space-y-2">
        <h2 className="font-semibold">{tt('admin.audit')}</h2>
        <Problem error={audit.error} />
        {audit.data ? <p className="text-sm">{tt('admin.auditSummary', { checked: audit.data.checked, faults: audit.data.faults })}</p> : null}
        <ul className="space-y-1 text-sm">
          {audit.data?.problems.map((f) => (
            <li key={`${f.kind}:${f.reference}`} className="rounded-lg border border-gray-200 p-3">
              <p className="font-semibold">{tt(`admin.severity.${f.severity}`)} · {tt(`admin.kind.${f.kind}` as never)}</p>
              <p>{f.business_name} · {f.reference} · {tt('admin.expected', { expected: f.expected, actual: f.actual })}</p>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
