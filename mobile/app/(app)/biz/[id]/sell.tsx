import { useLocalSearchParams } from 'expo-router';
import { SellScreen } from '@/features/market/Sell';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <SellScreen businessId={String(id)} />;
}
