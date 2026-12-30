'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useAuthManager } from '@/features/auth/auth-provider';
import { card } from '@/features/fleet/common';
import type { T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';

const DAYS = 30;
const pct = (v: number | null | undefined) => (v == null ? '—' : `${v}%`);

/** Sauti pilot numbers and the Stage 8 data gates (S24). Counts only. */
export function SautiDashboard() {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const pilot = useQuery({
    queryKey: ['admin', 'sauti'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin/voice/pilot', { params: { query: { days: DAYS } } })),
  });
  const ready = useQuery({
    queryKey: ['admin', 'readiness'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin/readiness')),
  });
  const p = pilot.data;
  return (
    <div className="space-y-3">
      <Problem error={pilot.error ?? ready.error} />
      {p ? (
        <section className={card}>
          {!p.enabled ? <p className="text-sm">{t('sauti.off')}</p> : null}
          <p className="font-semibold">{t(`sauti.verdict_${p.verdict}`)}</p>
          <dl className="grid grid-cols-2 gap-x-3 text-sm">
            <dt>{t('sauti.attempts', { days: DAYS })}</dt><dd>{p.attempts}</dd>
            <dt>{t('sauti.understood')}</dt><dd>{pct(p.understood_pct)}</dd>
            <dt>{t('sauti.sent')}</dt><dd>{p.submitted}</dd>
            <dt>{t('sauti.clean')}</dt><dd>{pct(p.clean_pct)}</dd>
            <dt>{t('sauti.latency')}</dt><dd>{p.p95_ms ?? '—'}</dd>
          </dl>
          <p className="font-semibold">{t('sauti.corrections')}</p>
          <p className="text-sm">{Object.entries(p.corrections).map(([k, v]) => `${t(`sauti.field_${k}`)}: ${v}`).join(' · ')}</p>
          <p className="font-semibold">{t('sauti.languages')}</p>
          <p className="text-sm">{Object.entries(p.by_language).map(([k, v]) => `${k}: ${v}`).join(' · ')}</p>
        </section>
      ) : null}
      {ready.data ? (
        <section className={card}>
          <h2 className="font-semibold">{t('sauti.readiness')}</h2>
          <ul className="space-y-1 text-sm">
            {ready.data.gates.map((g) => (
              <li key={g.code}>
                {t(`sauti.gate_${g.code}`, { count: ready.data.model_min_devices })}: {g.value} / {g.target} · {t(g.met ? 'sauti.met' : 'sauti.notMet')}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
