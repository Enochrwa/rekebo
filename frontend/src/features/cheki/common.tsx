'use client';

import type { components } from '@rekebo/api-client';
import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { TruthLabel } from '@/components/ui/truth-label';
import { money } from '@/features/quotes/lib';
import { day } from '@/features/fleet/common';
import { type T } from '@/features/market/common';

export type Inspection = components['schemas']['InspectionOut'];
export type Report = components['schemas']['InspectionReportOut'];
export type Inspector = components['schemas']['InspectorOut'];

export const rwf = (amount: number) => money(amount, 'RWF');

export function ReportCard({ report: r }: { report: Report }) {
  const t = useTranslations() as unknown as T;
  return (
    <section className="space-y-2 rounded-lg border border-gray-200 p-3">
      <p className="text-xl font-bold">{t(`cheki.result.${r.result}`)} · {t('cheki.grade', { grade: r.grade.toUpperCase() })}</p>
      <TruthLabel kind="inspected" label={t('truth.inspected')} />
      {r.voided ? <Alert kind="error">{t('cheki.voided')}</Alert> : !r.current ? <Alert kind="info">{t('cheki.outdated')}</Alert> : null}
      <p className="text-sm">{r.title}</p>
      <p className="text-sm">{t(r.identity_match ? 'cheki.matches' : 'cheki.mismatch')}</p>
      <ul className="divide-y text-sm">
        {r.items.map((i) => (
          <li key={i.key} className="flex justify-between gap-2 py-2">
            <span>{i.label}{i.critical ? ` (${t('cheki.critical')})` : ''}</span>
            <span className="shrink-0 font-semibold">{i.answer ? t(`cheki.answer.${i.answer}`) : '—'}</span>
          </li>
        ))}
      </ul>
      {r.photos?.length ? (
        <ul className="flex flex-wrap gap-2">
          {r.photos.map((p, i) => (
            <li key={p.id}>
              <a href={p.url} target="_blank" rel="noreferrer">
                <img src={p.url} alt={t('cheki.photo', { n: i + 1 })} className="size-24 rounded-lg border border-gray-200 object-cover" />
              </a>
            </li>
          ))}
        </ul>
      ) : r.photo_count ? <p className="text-xs text-gray-600">{t('cheki.photoCount', { count: r.photo_count })}</p> : null}
      {r.summary ? <p className="whitespace-pre-line text-sm">{r.summary}</p> : null}
      <p className="text-sm font-semibold">{t('cheki.inspector', { name: r.inspector.display_name })}</p>
      <p className="text-xs text-gray-600">{t('cheki.record', { reports: r.inspector.record.reports, passed: r.inspector.record.audits_passed, failed: r.inspector.record.audits_failed })}</p>
      <p className="text-xs text-gray-600">{t('cheki.verify', { code: r.code })} · {t('cheki.validUntil', { date: day(r.valid_until) })}</p>
    </section>
  );
}
