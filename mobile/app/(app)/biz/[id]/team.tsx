import { useLocalSearchParams } from 'expo-router';
import { TeamScreen } from '@/features/shop/TeamScreen';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <TeamScreen businessId={String(id)} />;
}
