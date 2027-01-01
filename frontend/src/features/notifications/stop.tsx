'use client';

import { unwrap, type ApiClient } from '@rekebo/api-client';
import { useMutation } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { publicClient } from '@/lib/public-client';

/** One tap, no login. A button (not on load) so link previewers cannot unsubscribe anyone. */
export function StopMessages({ token, client = publicClient() }: { token: string; client?: ApiClient }) {
  const t = useTranslations();
  // A link from an offer ends offers only; one from a repair message ends every message.
  const offers = token.startsWith('m-');
  const stop = useMutation({
    mutationFn: async () => {
      const r = await client.POST('/v1/public/notifications/stop', { body: { token } });
      if (!r.response.ok) unwrap(r);
    },
  });
  return (
    <main className="mx-auto max-w-md space-y-4 p-6">
      <h1 className="text-2xl font-bold">{t(offers ? 'social.stopTitle' : 'notices.stopTitle')}</h1>
      <p>{t(offers ? 'social.stopBody' : 'notices.stopBody')}</p>
      {stop.isSuccess ? <Alert kind="success">{t(offers ? 'social.stopped' : 'notices.stopped')}</Alert> : <Button loading={stop.isPending} onClick={() => stop.mutate()}>{t(offers ? 'social.stopAll' : 'notices.stopButton')}</Button>}
      {stop.isError ? <Alert kind="error">{t('notices.stopFailed')}</Alert> : null}
    </main>
  );
}
