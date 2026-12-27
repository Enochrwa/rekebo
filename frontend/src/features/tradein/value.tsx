'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { LISTING_GRADES, type ListingGrade } from '@rekebo/validators';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { TruthLabel } from '@/components/ui/truth-label';
import { useAuthManager } from '@/features/auth/auth-provider';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';

export type DeviceValue = components['schemas']['DeviceValueOut'];
type Range = components['schemas']['ValueRangeOut'];

function RangeBlock({ title, range, t }: { title: string; range: Range; t: T }) {
  return (
    <div className="space-y-1">
      <h3 className="text-sm font-medium text-gray-600">{title}</h3>
      <p className="text-xl font-bold">{t('value.range', { low: money(range.low, 'RWF'), high: money(range.high, 'RWF') })}</p>
      <p className="text-sm">{t('value.middle', { mid: money(range.mid, 'RWF') })}</p>
      <p className="text-sm font-medium">{t(`value.confidence.${range.confidence}`)}</p>
      <p className="text-xs text-gray-600">{t('value.basis', { observations: range.observations, shops: range.shops, sales: range.sales })}</p>
      {!range.same_grade ? <p className="text-xs text-gray-600">{t('value.mixed')}</p> : null}
    </div>
  );
}

/** A range with its confidence and date, or a plain statement that there is none. */
export function ValueSummary({ value, t }: { value: DeviceValue; t: T }) {
  if (value.state !== 'ok') {
    return <p className="text-sm text-gray-600">{t(value.state === 'no_model' ? 'value.noModel' : 'value.notEnough')}</p>;
  }
  const top = Math.max(1, ...value.history.map((p) => p.high));
  return (
    <div className="space-y-3">
      <TruthLabel kind="estimated" label={t('truth.estimated')} />
      {value.resale ? <RangeBlock title={t('value.resale')} range={value.resale} t={t} /> : null}
      {value.trade_in ? <RangeBlock title={t('value.tradeIn')} range={value.trade_in} t={t} /> : null}
      {value.history.length > 1 ? (
        <figure>
          <figcaption className="text-xs text-gray-600">{t('value.history')}</figcaption>
          <ul className="space-y-1">
            {value.history.map((p) => (
              <li key={p.on} className="flex items-center gap-2 text-xs">
                <span className="w-20 shrink-0 text-gray-600">{p.on.slice(0, 7)}</span>
                <span aria-hidden="true" className="h-2 rounded bg-teal-600" style={{ width: `${(p.mid / top) * 55}%` }} />
                <span>{money(p.mid, 'RWF')}</span>
              </li>
            ))}
          </ul>
        </figure>
      ) : null}
      <p className="text-xs text-gray-600">{t('value.asOf', { date: value.as_of })}</p>
    </div>
  );
}

export function ValueTracker({ deviceId }: { deviceId: string }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [grade, setGrade] = useState<ListingGrade | ''>('');
  const q = useQuery({
    queryKey: ['me', 'device', deviceId, 'value', grade],
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/devices/{device_id}/value', { params: { path: { device_id: deviceId }, query: grade ? { grade } : {} } })),
  });
  return (
    <div className="space-y-3">
      <p className="text-sm text-gray-600">{t('value.intro')}</p>
      <label className={fieldLabel}>{t('tradeIn.condition')}
        <select className={field} value={grade} onChange={(e) => setGrade(e.target.value as ListingGrade | '')}>
          <option value="">{t('value.anyCondition')}</option>
          {LISTING_GRADES.map((g) => <option key={g} value={g}>{g.toUpperCase()}: {t(`market.grade.${g}`)}</option>)}
        </select>
      </label>
      <Problem error={q.error} />
      {q.data ? <ValueSummary value={q.data} t={t} /> : null}
      {q.data?.paid ? <p className="text-sm">{t('value.paid', { amount: money(q.data.paid, 'RWF') })}</p> : null}
    </div>
  );
}
