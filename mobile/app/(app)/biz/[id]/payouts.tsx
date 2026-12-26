import { useLocalSearchParams } from 'expo-router';
import { PayoutsScreen } from '@/features/commission/Shop';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <PayoutsScreen businessId={String(id)} />;
}
