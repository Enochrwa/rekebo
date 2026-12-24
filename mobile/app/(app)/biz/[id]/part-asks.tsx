import { useLocalSearchParams } from 'expo-router';
import { PartAsksScreen } from '@/features/parts/Asks';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <PartAsksScreen businessId={String(id)} />;
}
