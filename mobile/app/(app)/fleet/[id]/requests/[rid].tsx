import { useLocalSearchParams } from 'expo-router';
import { RequestScreen } from '@/features/fleet/Requests';

export default function Screen() {
  const { id, rid } = useLocalSearchParams<{ id: string; rid: string }>();
  return <RequestScreen organisationId={String(id)} requestId={String(rid)} />;
}
