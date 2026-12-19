'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useAuthManager } from '@/features/auth/auth-provider';
import { CaseView, unwrapDispute } from './case-view';
import { loose, type CaseApi } from './lib';

/** The signed-in customer's own page for one case (the link in their alerts). */
export function MyDisputeDetail({ disputeId }: { disputeId: string }) {
  const tt = useTranslations('disputes');
  const auth = useAuthManager();
  const params = { path: { dispute_id: disputeId } };
  const api: CaseApi = {
    load: async () => unwrapDispute(await loose(auth.client).GET('/v1/me/disputes/{dispute_id}', { params }) as never),
    act: async (action, body) => unwrapDispute(await loose(auth.client).POST(`/v1/me/disputes/{dispute_id}/${action}`, { params, ...(body ? { body } : {}) }) as never),
  };
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <Link href="/me/repairs" className="inline-flex min-h-12 items-center text-teal-700">← {tt('back')}</Link>
      <CaseView queryKey={['dispute', disputeId]} api={api} />
    </main>
  );
}
