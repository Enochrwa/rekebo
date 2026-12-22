import type { components } from '@rekebo/api-client';
import { TruthLabel } from '@/components/ui/truth-label';
import type { T } from '@/features/devices/lib';

/** Pure markup, shared by the signed-in device page and the public pages without JavaScript. */
export type Profile = components['schemas']['ModelProfileOut'];
export type Impact = components['schemas']['ImpactOut'];

export function ImpactFigure({ impact, t }: { impact: Impact; t: T }) {
  return (
    <section className="space-y-1 rounded-lg border border-gray-200 p-3" data-testid="impact">
      <h2 className="flex flex-wrap items-center gap-2 font-semibold">
        {t('care.impact.title')}
        <TruthLabel kind={impact.truth_label} label={t(`truth.${impact.truth_label}`)} />
      </h2>
      <p className="text-sm">
        {impact.devices ? t('care.impact.figure', { devices: impact.devices, kg: ((impact.grams ?? 0) / 1000).toFixed(1) }) : t('care.impact.none')}
      </p>
      <p className="text-xs text-gray-600">{t('care.impact.method', { version: impact.method_version })}</p>
    </section>
  );
}

export function ProfileView({ profile: p, t }: { profile: Profile; t: T }) {
  const lists = [
    ['strengths', p.strengths],
    ['limits', p.limits],
    ['issues', p.common_issues],
    ['care', p.care_tips],
  ] as const;
  return (
    <div className="space-y-3">
      <p className="flex flex-wrap items-center gap-2 text-sm text-gray-600">
        <TruthLabel kind={p.truth_label} label={t(`truth.${p.truth_label}`)} />
        {p.release_year ? <span>{t('care.know.released', { year: p.release_year })}</span> : null}
        {p.support_until ? <span>{t('care.know.supportUntil', { date: p.support_until })}</span> : null}
        {p.source_note ? <span>{t('care.know.source', { source: p.source_note })}</span> : null}
      </p>
      {p.specs.length ? (
        <dl aria-label={t('care.know.specs')} className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
          {p.specs.map((s) => (
            <div key={s.label} className="contents">
              <dt className="text-gray-600">{s.label}</dt>
              <dd>{s.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {lists.map(([key, items]) =>
        items.length ? (
          <div key={key}>
            <h3 className="font-semibold">{t(`care.know.${key}`)}</h3>
            <ul className="list-disc pl-5 text-sm">{items.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
        ) : null,
      )}
      {p.repair_stats ? (
        <div>
          <h3 className="flex flex-wrap items-center gap-2 font-semibold">
            {t('care.know.stats')}
            <TruthLabel kind={p.repair_stats.truth_label} label={t(`truth.${p.repair_stats.truth_label}`)} />
          </h3>
          <p className="text-sm">{t('care.know.statsTotal', { count: p.repair_stats.devices_repaired })}</p>
          <ul className="list-disc pl-5 text-sm">
            {p.repair_stats.components.map((c) => (
              <li key={c.component}>{t('care.know.statsLine', { component: t(`passport.component.${c.component}`), count: c.devices })}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
