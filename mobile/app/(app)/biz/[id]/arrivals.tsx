import { useLocalSearchParams } from 'expo-router';
import { ShopArrivalsScreen } from '@/features/arrivals/ShopArrivalsScreen';

export default function Arrivals() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopArrivalsScreen businessId={String(id)} />;
}
