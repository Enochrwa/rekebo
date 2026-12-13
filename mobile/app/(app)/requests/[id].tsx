import { useLocalSearchParams } from 'expo-router';
import { RequestDetailScreen } from '@/features/requests/CustomerScreens';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <RequestDetailScreen requestId={id} />;
}
