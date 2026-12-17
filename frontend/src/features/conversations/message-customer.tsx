'use client';

import { useMutation } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useRouter } from 'next/navigation';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { problemRef } from '@/lib/api-errors';
import { useConversationApi } from './thread';

/** On a request page: open (or return to) the thread with that customer. No phone needed. */
export function MessageCustomer({ businessId, requestId }: { businessId: string; requestId: string }) {
  const t = useTranslations('chat');
  const tr = useTranslations();
  const router = useRouter();
  const api = useConversationApi({ kind: 'shop', businessId });
  const open = useMutation({
    mutationFn: () => api.open({ requestId }),
    onSuccess: (c) => router.push(`/shop/${businessId}/messages/${c.id}`),
  });
  const failed = open.isError ? problemRef(open.error) : null;
  return (
    <div className="space-y-2">
      <Button variant="secondary" loading={open.isPending} onClick={() => open.mutate()}>{t('messageCustomer')}</Button>
      {failed ? <Alert kind="error">{tr(failed.key, failed.values)}</Alert> : null}
    </div>
  );
}
