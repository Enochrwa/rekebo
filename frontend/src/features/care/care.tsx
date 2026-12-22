'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Field } from '@/components/ui/field';
import { TruthLabel } from '@/components/ui/truth-label';
import { useAuthManager } from '@/features/auth/auth-provider';
import { uploadReceipt, type T } from '@/features/devices/lib';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { ImpactFigure, ProfileView } from './profile-view';

type Prefs = components['schemas']['ReminderPrefsOut'];

const useT = (): T => useTranslations() as unknown as T;

function Problem({ error }: { error: unknown }) {
  const t = useT();
  return error ? <Alert kind="error">{t(problemRef(error).key)}</Alert> : null;
}

/** S12-03: server-driven questions, so a new question needs only its strings here. */
export function GuidedCheck({ deviceId }: { deviceId: string }) {
  const t = useT();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [shot, setShot] = useState<File | null>(null);
  const path = { device_id: deviceId };
  const questions = useQuery({ queryKey: ['health-questions'], staleTime: 3_600_000, queryFn: async () => unwrap(await auth.client.GET('/v1/health-questions')) });
  const history = useQuery({ queryKey: ['me', 'health-checks', deviceId], queryFn: async () => unwrap(await auth.client.GET('/v1/me/devices/{device_id}/health-checks', { params: { path } })) });
  const run = useMutation({
    mutationFn: async () => {
      const screenshot_media_id = shot ? await uploadReceipt(auth, shot) : null;
      return unwrap(await auth.client.POST('/v1/me/devices/{device_id}/health-checks', { params: { path }, body: { answers, screenshot_media_id } }));
    },
    onSuccess: () => {
      setAnswers({});
      setShot(null);
      void qc.invalidateQueries({ queryKey: ['me', 'health-checks', deviceId] });
      void qc.invalidateQueries({ queryKey: ['me', 'device', deviceId] });
    },
  });
  const latest = run.data ?? (Array.isArray(history.data) ? history.data[0] : undefined);
  return (
    <div className="space-y-3">
      <p className="text-sm text-gray-600">{t('care.check.hint')}</p>
      {(Array.isArray(questions.data) ? questions.data : []).map((q) => (
        <fieldset key={q.id} className="space-y-1">
          <legend className="text-sm font-medium">{t(`care.check.q.${q.id}`)}</legend>
          <div className="flex flex-wrap gap-2">
            {q.answers.map((a) => (
              <label key={a} className={`flex min-h-12 cursor-pointer items-center rounded-full border px-4 text-sm focus-within:ring-2 ${answers[q.id] === a ? 'border-teal-600 bg-teal-50 font-semibold' : 'border-gray-300'}`}>
                <input type="radio" className="sr-only" name={`${deviceId}-${q.id}`} checked={answers[q.id] === a} onChange={() => setAnswers((x) => ({ ...x, [q.id]: a }))} />
                {t(`care.check.a.${a}`)}
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      <label className="block text-sm font-medium">
        {t('care.check.screenshot')}
        <input type="file" accept="image/*" className="mt-1 block w-full text-sm" onChange={(e) => setShot(e.target.files?.[0] ?? null)} />
        <span className="text-xs font-normal text-gray-600">{t('care.check.screenshotHint')}</span>
      </label>
      <Problem error={run.error ?? questions.error} />
      <Button loading={run.isPending} disabled={Object.keys(answers).length === 0} onClick={() => run.mutate()}>{t('care.check.submit')}</Button>
      {latest ? (
        <div role="status" data-testid="check-result" className={`space-y-2 rounded-lg border p-3 ${latest.overall === 'act' ? 'border-danger' : 'border-gray-200'}`}>
          <p className="flex flex-wrap items-center gap-2 font-semibold">
            {t(`care.check.result.${latest.overall}`)}
            <TruthLabel kind={latest.truth_label} label={t(`truth.${latest.truth_label}`)} />
          </p>
          <ul className="list-disc pl-5 text-sm">{latest.findings?.map((f) => <li key={f.code}>{t(`care.check.finding.${f.code}`)}</li>)}</ul>
          {latest.screenshot_url ? <a className="text-sm underline" href={latest.screenshot_url} target="_blank" rel="noreferrer">{t('care.check.viewScreenshot')}</a> : null}
          {latest.overall !== 'good' ? <Link href="/request" className="inline-flex min-h-12 items-center font-semibold text-teal-800 underline">{t('care.check.findShop')}</Link> : null}
        </div>
      ) : null}
    </div>
  );
}

/** Know Your Device, shown only when the model has a published page. */
export function KnowMyDevice({ deviceId }: { deviceId: string }) {
  const t = useT();
  const auth = useAuthManager();
  const q = useQuery({
    queryKey: ['me', 'know', deviceId],
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/devices/{device_id}/know', { params: { path: { device_id: deviceId }, query: { lang: apiLang() } } })),
  });
  if (!q.data?.slug) return null;
  return (
    <section className="space-y-2">
      <h2 className="text-lg font-semibold">{t('care.know.title')}</h2>
      <ProfileView profile={q.data} t={t} />
    </section>
  );
}

/** S12-04: every switch is off until the person turns it on. */
export function Reminders() {
  const t = useT();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const prefs = useQuery({ queryKey: ['me', 'reminder-prefs'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/reminder-preferences')) });
  const list = useQuery({ queryKey: ['me', 'reminders'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/reminders')) });
  const [draft, setDraft] = useState<Partial<Prefs>>({});
  const save = useMutation({
    mutationFn: async () => unwrap(await auth.client.PUT('/v1/me/reminder-preferences', { body: draft })),
    onSuccess: (saved) => {
      qc.setQueryData(['me', 'reminder-prefs'], saved);
      setDraft({});
      void qc.invalidateQueries({ queryKey: ['me', 'reminders'] });
    },
  });
  const dismiss = useMutation({
    mutationFn: async (id: string) => { await auth.client.POST('/v1/me/reminders/{reminder_id}/dismiss', { params: { path: { reminder_id: id } } }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['me', 'reminders'] }),
  });
  if (typeof prefs.data?.battery !== 'boolean') return <Problem error={prefs.error} />;
  const v = { ...prefs.data, ...draft };
  const set = (p: Partial<Prefs>) => setDraft((d) => ({ ...d, ...p }));
  return (
    <section aria-labelledby="rem-h" className="space-y-3">
      <h2 id="rem-h" className="text-lg font-semibold">{t('care.reminders.title')}</h2>
      <p className="text-sm text-gray-600">{t('care.reminders.intro')}</p>
      <ul className="space-y-2">
        {(Array.isArray(list.data) ? list.data : []).map((r) => (
          <li key={r.id} className="flex items-center justify-between gap-2 rounded-lg border border-gray-200 p-3 text-sm">
            <Link href={`/me/devices/${r.device_id}`} className="underline">
              {r.kind === 'warranty_expiry'
                ? t('care.reminders.warrantyDue', { device: r.device, date: r.expires_on ?? '' })
                : t('care.reminders.batteryDue', { device: r.device, date: r.due_at.slice(0, 10) })}
            </Link>
            <button type="button" className="min-h-12 shrink-0 px-2 underline" onClick={() => dismiss.mutate(r.id)}>{t('care.reminders.dismiss')}</button>
          </li>
        ))}
      </ul>
      <Checkbox label={t('care.reminders.warranty')} checked={v.warranty} onChange={(e) => set({ warranty: e.target.checked })} />
      {v.warranty ? <Field label={t('care.reminders.lead')} type="number" min={1} max={60} value={v.warranty_lead_days} onChange={(e) => set({ warranty_lead_days: Number(e.target.value) })} /> : null}
      <Checkbox label={t('care.reminders.battery')} checked={v.battery} onChange={(e) => set({ battery: e.target.checked })} />
      {v.battery ? <Field label={t('care.reminders.interval')} type="number" min={30} max={365} value={v.battery_interval_days} onChange={(e) => set({ battery_interval_days: Number(e.target.value) })} /> : null}
      <Problem error={save.error} />
      {save.isSuccess && Object.keys(draft).length === 0 ? <p role="status" className="text-sm">{t('care.reminders.saved')}</p> : null}
      <Button variant="secondary" disabled={Object.keys(draft).length === 0} loading={save.isPending} onClick={() => save.mutate()}>{t('care.reminders.save')}</Button>
    </section>
  );
}

export function ImpactCard({ businessId }: { businessId?: string }) {
  const t = useT();
  const auth = useAuthManager();
  const q = useQuery({
    queryKey: businessId ? ['biz', businessId, 'impact'] : ['me', 'impact'],
    queryFn: async () =>
      businessId
        ? unwrap(await auth.client.GET('/v1/businesses/{business_id}/impact', { params: { path: { business_id: businessId } } }))
        : unwrap(await auth.client.GET('/v1/me/impact')),
  });
  return q.data?.truth_label ? <ImpactFigure impact={q.data} t={t} /> : null;
}
