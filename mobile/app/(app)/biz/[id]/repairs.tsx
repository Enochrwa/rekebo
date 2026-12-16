import { useLocalSearchParams } from 'expo-router';
import { ShopRepairsScreen } from '@/features/tickets/ShopRepairsScreen';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopRepairsScreen businessId={id} />;
}
