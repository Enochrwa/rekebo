'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { messageFor } from '@/features/auth/errors';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';

export function ConsentsPanel() {
  const t = useTranslations();
  const auth = useAuthManager();
  const { user } = useAuthState();
  const qc = useQueryClient();
  const key = ['me', 'consents'];
  const consents = useQuery({
    queryKey: key,
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/consents')),
  });
  const save = useMutation({
    mutationFn: async (items: { purpose: string; version: number; granted: boolean }[]) =>
      unwrap(await auth.client.PUT('/v1/me/consents', { body: { items } })),
    onSuccess: async (data) => {
      qc.setQueryData(key, data);
      // Refresh `pending_consents` on the cached profile.
      const me = unwrap(await auth.client.GET('/v1/me'));
      auth.setUser(me);
    },
  });

  const pending = user?.pending_consents ?? [];

  return (
    <section aria-labelledby="privacy-h" className="space-y-3">
      <h2 id="privacy-h" className="text-lg font-semibold">
        {t('account.privacy.title')}
      </h2>
      <p className="text-sm text-gray-600">{t('account.privacy.intro')}</p>

      {pending.length > 0 ? (
        <div className="space-y-2 rounded-lg border border-gold-500 bg-gold-50 p-4">
          <p className="font-semibold">{t('consent.reprompt.title')}</p>
          <p className="text-sm">{t('consent.reprompt.body')}</p>
          <Button loading={save.isPending} onClick={() => save.mutate(pending.map((p) => ({ ...p, granted: true })))}>
            {t('consent.reprompt.accept')}
          </Button>
        </div>
      ) : null}

      {save.isError ? <Alert kind="error">{t(messageFor(save.error).key)}</Alert> : null}
      <div className="space-y-1 rounded-lg border border-gray-200 bg-white p-3">
        {(consents.data ?? []).map((c) => (
          <Checkbox
            key={c.purpose}
            checked={c.granted && c.up_to_date}
            disabled={c.required || save.isPending}
            onChange={(e) => save.mutate([{ purpose: c.purpose, version: c.current_version, granted: e.target.checked }])}
            label={
              <>
                {t(`consent.purposes.${c.purpose}.title`)}
                {c.required ? <span className="ml-2 text-xs text-gray-600">({t('consent.required')})</span> : null}
              </>
            }
            description={t(`consent.purposes.${c.purpose}.description`)}
          />
        ))}
      </div>
    </section>
  );
}
