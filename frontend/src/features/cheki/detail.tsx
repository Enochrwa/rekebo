'use client';

import { unwrap } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useAuthManager } from '@/features/auth/auth-provider';
import { page } from '@/features/fleet/common';
import { type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { publicClient } from '@/lib/public-client';
import { ReportCard } from './common';
import { CustomerView } from './customer';
import { InspectorView } from './inspector';

export function InspectionDetail({ id }: { id: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const q = useQuery({ queryKey: ['cheki', 'job', id, lang], queryFn: async () => unwrap(await auth.client.GET('/v1/cheki/inspections/{inspection_id}', { params: { path: { inspection_id: id }, query: { lang } } })) });
  const job = q.data;
  return (
    <main className={page}>
      <Link href={job?.role === 'inspector' ? '/cheki/inspector' : '/cheki'} className="text-sm text-teal-700 underline">{t('cheki.title')}</Link>
      <Problem error={q.error} />
      {job ? (
        <>
          <h1 className="text-2xl font-bold">{job.title}</h1>
          <p className="text-sm text-gray-600">{t(`cheki.status.${job.status}`)} · {job.district_name}</p>
          {job.role === 'inspector' ? <InspectorView job={job} /> : <CustomerView job={job} />}
        </>
      ) : null}
    </main>
  );
}

export function PublicReport({ code }: { code: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const q = useQuery({ queryKey: ['cheki', 'report', code, lang], retry: false, queryFn: async () => unwrap(await publicClient().GET('/v1/public/cheki/reports/{code}', { params: { path: { code }, query: { lang } } })) });
  return (
    <main className={page}>
      <h1 className="text-2xl font-bold">{t('cheki.title')}</h1>
      <Problem error={q.error} />
      {q.data ? <ReportCard report={q.data} /> : null}
    </main>
  );
}
