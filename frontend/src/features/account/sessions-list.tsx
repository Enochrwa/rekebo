'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { relativeTime } from '@/lib/time';

export function SessionsList() {
  const t = useTranslations();
  const locale = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const key = ['me', 'sessions'];
  const sessions = useQuery({
    queryKey: key,
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/sessions')),
  });
  const revoke = useMutation({
    mutationFn: async (id: string) => {
      const r = await auth.client.DELETE('/v1/me/sessions/{session_id}', { params: { path: { session_id: id } } });
      if (!r.response.ok && r.response.status !== 404) unwrap(r);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });
  const revokeOthers = useMutation({
    mutationFn: async () => unwrap(await auth.client.DELETE('/v1/me/sessions')),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });

  const rows = sessions.data ?? [];
  const others = rows.filter((s) => !s.current);
  const now = new Date();

  return (
    <section aria-labelledby="sessions-h" className="space-y-3">
      <h2 id="sessions-h" className="text-lg font-semibold">
        {t('account.sessions.title')}
      </h2>
      <p className="text-sm text-gray-600">{t('account.sessions.intro')}</p>
      {sessions.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
        {rows.map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-3 p-3">
            <div>
              <p className="font-medium">
                {s.device_label ?? t('account.sessions.unknownDevice')}
                {s.current ? <span className="ml-2 rounded bg-teal-50 px-2 py-0.5 text-xs text-teal-700">{t('account.sessions.current')}</span> : null}
              </p>
              <p className="text-sm text-gray-600">{t('account.sessions.lastActive', { when: relativeTime(s.last_seen_at, now, locale) })}</p>
            </div>
            {!s.current ? (
              <Button variant="secondary" className="w-auto" loading={revoke.isPending && revoke.variables === s.id} onClick={() => revoke.mutate(s.id)}>
                {t('account.sessions.signOut')}
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
      {others.length > 0 ? (
        <Button variant="danger" loading={revokeOthers.isPending} onClick={() => revokeOthers.mutate()}>
          {t('account.sessions.signOutOthers')}
        </Button>
      ) : sessions.isSuccess ? (
        <p className="text-sm text-gray-600">{t('account.sessions.empty')}</p>
      ) : null}
    </section>
  );
}
