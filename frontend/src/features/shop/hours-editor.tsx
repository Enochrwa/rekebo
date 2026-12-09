'use client';

import { useLocale, useTranslations } from 'next-intl';
import { Button } from '@/components/ui/button';
import { DAYS, PRESET_EVERY, PRESET_WEEK, weekdayName, type Schedule } from './hours';

export function HoursEditor({ value, onChange }: { value: Schedule; onChange: (s: Schedule) => void }) {
  const t = useTranslations();
  const locale = useLocale();
  const set = (d: number, patch: Partial<Schedule[number]>) => onChange({ ...value, [d]: { ...value[d]!, ...patch } });
  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-medium text-gray-800">{t('wizard.contact.hoursTitle')}</legend>
      <div className="flex gap-2">
        <Button type="button" variant="secondary" onClick={() => onChange(PRESET_WEEK())}>{t('wizard.contact.presetWeek')}</Button>
        <Button type="button" variant="secondary" onClick={() => onChange(PRESET_EVERY())}>{t('wizard.contact.presetEvery')}</Button>
      </div>
      <ul className="divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white">
        {DAYS.map((d) => {
          const day = value[d]!;
          return (
            <li key={d} className="flex min-h-12 flex-wrap items-center gap-2 px-3 py-2">
              <label className="flex w-36 items-center gap-2">
                <input type="checkbox" checked={day.open} onChange={(e) => set(d, { open: e.target.checked })} className="size-5 accent-teal-600" />
                <span>{weekdayName(d, locale)}</span>
              </label>
              {day.open ? (
                <>
                  <input aria-label={`${weekdayName(d, locale)} ${t('wizard.contact.opens')}`} type="time" value={day.opens} onChange={(e) => set(d, { opens: e.target.value })} className="min-h-10 rounded border border-gray-300 px-2" />
                  <span aria-hidden>–</span>
                  <input aria-label={`${weekdayName(d, locale)} ${t('wizard.contact.closes')}`} type="time" value={day.closes} onChange={(e) => set(d, { closes: e.target.value })} className="min-h-10 rounded border border-gray-300 px-2" />
                </>
              ) : (
                <span className="text-gray-500">{t('wizard.contact.closed')}</span>
              )}
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}
