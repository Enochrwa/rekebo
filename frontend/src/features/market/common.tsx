'use client';

import type { components } from '@rekebo/api-client';
import { CHECK_VALUES, type CheckName, type DeviceChecks } from '@rekebo/validators';
import { useTranslations } from 'next-intl';
import { Checkbox } from '@/components/ui/checkbox';
import { TruthLabel } from '@/components/ui/truth-label';

export type Listing = components['schemas']['ListingOut'];
export type ShopListing = components['schemas']['ShopListingOut'];
export type T = (key: string, values?: Record<string, string | number>) => string;

export const field = 'mt-1 min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3';
export const fieldLabel = 'block text-sm font-medium';
export const CHECK_NAMES = Object.keys(CHECK_VALUES) as CheckName[];

/** The two grades side by side: what the seller says, and what an inspection found. They are
 *  never merged into one, so a buyer always knows whose word each is. */
export function GradePair({ listing }: { listing: Pick<Listing, 'declared' | 'inspected'> }) {
  const t = useTranslations() as unknown as T;
  const cell = (heading: string, grade: string | null, kind: 'reported' | 'inspected') => (
    <div className="flex-1 space-y-1 p-3">
      <p className="text-xs text-gray-600">{heading}</p>
      {grade ? (
        <>
          <p className="text-3xl font-bold leading-none" aria-label={t('market.gradeN', { grade: grade.toUpperCase() })}>{grade.toUpperCase()}</p>
          <p className="text-sm">{t(`market.grade.${grade}`)}</p>
          <TruthLabel kind={kind} label={t(`truth.${kind}`)} />
        </>
      ) : (
        <p className="text-sm text-gray-600">{t('market.notInspected')}</p>
      )}
    </div>
  );
  return (
    <div className="flex divide-x divide-gray-200 rounded-lg border border-gray-200">
      {cell(t('market.sellerSays'), listing.declared.grade, 'reported')}
      {cell(t('market.inspection'), listing.inspected?.grade ?? null, 'inspected')}
    </div>
  );
}

export function checkText(t: T, name: CheckName | 'powers_on', checks: DeviceChecks): string {
  const value = name === 'powers_on' ? (checks.powers_on ? 'yes' : 'no') : checks[name];
  return t(`market.value.${value}`);
}

export function ChecksTable({ listing }: { listing: Listing }) {
  const t = useTranslations() as unknown as T;
  const found = listing.inspected?.checks as DeviceChecks | undefined;
  return (
    <table className="w-full text-left text-sm">
      <thead>
        <tr className="text-gray-600">
          <td />
          <th scope="col" className="py-1 font-medium">{t('market.sellerSays')}</th>
          {found ? <th scope="col" className="py-1 font-medium">{t('market.inspection')}</th> : null}
        </tr>
      </thead>
      <tbody>
        {(['powers_on', ...CHECK_NAMES] as const).map((name) => (
          <tr key={name} className="border-t border-gray-200 align-top">
            <th scope="row" className="py-2 pr-2 font-normal text-gray-600">{t(`market.checks.${name}`)}</th>
            <td className="py-2">{checkText(t, name, listing.declared.checks as DeviceChecks)}</td>
            {found ? <td className="py-2 font-semibold">{checkText(t, name, found)}</td> : null}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function ChecksFields({ value, onChange }: { value: DeviceChecks; onChange: (v: DeviceChecks) => void }) {
  const t = useTranslations() as unknown as T;
  return (
    <div className="space-y-2">
      <Checkbox label={t('market.checks.powers_on')} checked={value.powers_on} onChange={(e) => onChange({ ...value, powers_on: e.target.checked })} />
      {CHECK_NAMES.map((name) => (
        <label key={name} className={fieldLabel}>
          {t(`market.checks.${name}`)}
          <select className={field} value={value[name]} onChange={(e) => onChange({ ...value, [name]: e.target.value })}>
            {CHECK_VALUES[name].map((v) => <option key={v} value={v}>{t(`market.value.${v}`)}</option>)}
          </select>
        </label>
      ))}
    </div>
  );
}
