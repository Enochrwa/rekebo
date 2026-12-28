import { useLocalSearchParams } from 'expo-router';
import { ShopFleetScreen } from '@/features/fleet/Shop';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopFleetScreen businessId={String(id)} />;
}
