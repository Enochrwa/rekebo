'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { problemRef } from '@/lib/api-errors';

type Advice = components['schemas']['AdviceOut'];
const CONDITIONS = ['unknown', 'works_well', 'some_faults', 'many_faults'] as const;
const input = 'mt-1 min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3';
const whole = (v: string) => Number(v.replace(/\D/g, ''));

/** Repair or replace: the person's own figures, plus what Rekebo knows about their device. */
export function Advisor({ deviceId, repairCost }: { deviceId?: string; repairCost?: number }) {
  const t = useTranslations('advisor');
  const tr = useTranslations();
  const auth = useAuthManager();
  const [repair, setRepair] = useState(repairCost ? String(repairCost) : '');
  const [replacement, setReplacement] = useState('');
  const [age, setAge] = useState('');
  const [condition, setCondition] = useState<(typeof CONDITIONS)[number]>('unknown');
  const run = useMutation({
    mutationFn: async () =>
      unwrap(await auth.client.POST('/v1/advisor/repair-or-replace', {
        body: {
          repair_cost: whole(repair),
          replacement_cost: whole(replacement),
          ...(age.trim() ? { age_months: whole(age) } : {}),
          ...(condition !== 'unknown' ? { condition } : {}),
          ...(deviceId ? { device_id: deviceId } : {}),
        },
      })),
  });
  const ready = whole(repair) > 0 && whole(replacement) > 0;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ready) run.mutate();
  };
  return (
    <div className="space-y-3">
      <p className="text-sm text-gray-600">{t('intro')}</p>
      <form onSubmit={submit} className="space-y-3">
        <label className="block text-sm font-medium">{t('repairCost')}<input className={input} inputMode="numeric" value={repair} maxLength={11} onChange={(e) => setRepair(e.target.value)} /></label>
        <label className="block text-sm font-medium">{t('replacementCost')}<input className={input} inputMode="numeric" value={replacement} maxLength={11} onChange={(e) => setReplacement(e.target.value)} /></label>
        <label className="block text-sm font-medium">{t('age')}<input className={input} inputMode="numeric" value={age} maxLength={3} onChange={(e) => setAge(e.target.value)} /></label>
        <label className="block text-sm font-medium">{t('condition')}
          <select className={input} value={condition} onChange={(e) => setCondition(e.target.value as typeof condition)}>
            {CONDITIONS.map((c) => <option key={c} value={c}>{t(`conditions.${c}`)}</option>)}
          </select>
        </label>
        <Button type="submit" disabled={!ready} loading={run.isPending}>{t('run')}</Button>
      </form>
      {run.error ? <Alert kind="error">{tr(problemRef(run.error).key as never)}</Alert> : null}
      {run.data ? <Result advice={run.data} /> : null}
    </div>
  );
}

function Result({ advice }: { advice: Advice }) {
  const t = useTranslations('advisor');
  return (
    <section className="space-y-2 rounded-lg border border-teal-600 p-3" aria-live="polite">
      {advice.safety.includes('battery_swollen') ? <Alert kind="error">{t('battery')}</Alert> : null}
      <h3 className="text-lg font-bold">{t(`verdict.${advice.verdict}`)}</h3>
      <p className="text-sm">{t('percent', { percent: advice.cost_percent })}</p>
      <p className="text-sm">{advice.saving >= 0 ? t('saving', { amount: money(advice.saving) }) : t('extra', { amount: money(-advice.saving) })}</p>
      <h4 className="text-sm font-semibold">{t('why')}</h4>
      <ul className="list-disc pl-5 text-sm">
        {advice.reasons.map((r) => <li key={r.code}>{t(`reason.${r.code}` as never)}</li>)}
      </ul>
      {advice.verdict !== 'repair' ? <p className="text-sm">{t('backup')}</p> : null}
      <p className="text-xs text-gray-600">{t(`confidence.${advice.confidence}`)}</p>
    </section>
  );
}
