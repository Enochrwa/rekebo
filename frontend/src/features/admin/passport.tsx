'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { dayLabel } from '@/features/devices/lib';
import { problemRef } from '@/lib/api-errors';
import { can } from '@/lib/permissions';

/** Is every device history still exactly as it was written? Counts, last full check, and any broken chain. */
export function PassportIntegrity() {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const roles = useAuthState().user?.roles;
  const q = useQuery({ queryKey: ['admin', 'passport'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/passport/integrity')) });
  const run = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/admin/passport/integrity')),
    onSuccess: (d) => qc.setQueryData(['admin', 'passport'], d),
  });
  const d = q.data;
  const err = q.error ?? run.error;
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl font-bold">{t('passport.integrity.title')}</h1>
      {err ? <Alert kind="error">{t(problemRef(err).key as never)}</Alert> : null}
      {d ? (
        <>
          <dl className="grid grid-cols-2 gap-3">
            {([['devices', d.devices], ['events', d.events], ['failures', d.failures], ['described', d.described], ['withId', d.with_identifier]] as const).map(([k, v]) => (
              <div key={k} className="rounded-lg border border-gray-200 p-3"><dt className="text-sm text-gray-600">{t(`passport.integrity.${k}`)}</dt><dd className="text-2xl font-bold">{v}</dd></div>
            ))}
          </dl>
          <p className="text-sm text-gray-600">{d.last_run_at ? t('passport.integrity.lastRun', { date: dayLabel(d.last_run_at) }) : t('passport.integrity.never')}</p>
          {d.failed.length === 0 ? <p className="rounded-lg bg-teal-50 p-3 text-teal-900">{t('passport.integrity.ok')}</p> : (
            <section className="space-y-2"><h2 className="font-semibold">{t('passport.integrity.failed')}</h2>
              <ul className="space-y-1">{d.failed.map((f) => <li key={f.device_id} className="rounded-lg bg-red-50 p-3 text-sm"><code>{f.device_id}</code> · {t('passport.integrity.problem', { problem: f.problem ?? '' })}</li>)}</ul>
            </section>
          )}
        </>
      ) : null}
      {can(roles, 'business.moderate') ? <Button loading={run.isPending} onClick={() => run.mutate()}>{t('passport.integrity.run')}</Button> : null}
    </main>
  );
}
