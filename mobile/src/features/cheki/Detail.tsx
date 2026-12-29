import { useQuery } from '@tanstack/react-query';
import { Text } from 'react-native';
import { Screen, useFleet } from '@/features/fleet/common';
import { call } from '@/lib/call';
import { Loading, Muted, RetryBlock } from '@/ui';
import { CustomerView } from './Customer';
import { InspectorView } from './Inspector';

export function InspectionScreen({ id }: { id: string }) {
  const { t, lang, auth, th } = useFleet();
  const q = useQuery({ queryKey: ['cheki', 'job', id, lang], queryFn: () => call(auth.client.GET('/v1/cheki/inspections/{inspection_id}', { params: { path: { inspection_id: id }, query: { lang } } })) });
  const job = q.data;
  return (
    <Screen>
      {q.isPending ? <Loading /> : null}
      {q.isError ? <RetryBlock error={q.error} hasCache={!!q.data} onRetry={() => void q.refetch()} /> : null}
      {job ? (
        <>
          <Text style={{ color: th.text, fontWeight: '700', fontSize: 20 }}>{job.title}</Text>
          <Muted>{`${t(`cheki.status.${job.status}`)} · ${job.district_name ?? ''}`}</Muted>
          {job.role === 'inspector' ? <InspectorView job={job} /> : <CustomerView job={job} />}
        </>
      ) : null}
    </Screen>
  );
}
