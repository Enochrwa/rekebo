'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useFormatter, useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';

const KEY = ['me', 'push-tokens'];

/** The phones that get alerts (S9-04). The server never sends the token back: only an id. */
export function PhonesPanel() {
  const t = useTranslations('phones');
  const format = useFormatter();
  const auth = useAuthManager();
  const queryClient = useQueryClient();
  const phones = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/push-tokens')),
  });
  const remove = useMutation({
    mutationFn: async (id: string) => unwrap(await auth.client.DELETE('/v1/me/push-tokens/{token_id}', { params: { path: { token_id: id } } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
  if (phones.isLoading) return null;
  return (
    <section aria-labelledby="phones-h" className="space-y-3">
      <h2 id="phones-h" className="text-xl font-semibold">{t('title')}</h2>
      <p className="text-gray-700">{t('intro')}</p>
      {phones.isError || remove.isError ? <Alert kind="error">{t('error')}</Alert> : null}
      {remove.isSuccess ? <Alert kind="success">{t('removed')}</Alert> : null}
      {phones.data && phones.data.length === 0 ? <p className="text-gray-600">{t('empty')}</p> : null}
      <ul className="space-y-2">
        {(phones.data ?? []).map((phone) => (
          <li key={phone.id} className="flex items-center justify-between gap-3 rounded-lg border border-gray-200 p-3">
            <span>
              <span className="block font-medium">{t(phone.platform)}</span>
              <span className="block text-sm text-gray-600">{t('lastSeen', { date: format.dateTime(new Date(phone.last_seen_at), { dateStyle: 'medium' }) })}</span>
            </span>
            <Button type="button" variant="secondary" className="w-auto" aria-label={t('removeAria')} disabled={remove.isPending} onClick={() => remove.mutate(phone.id)}>
              {t('remove')}
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
