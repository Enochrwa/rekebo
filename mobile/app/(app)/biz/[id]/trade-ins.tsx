import { useLocalSearchParams } from 'expo-router';
import { ShopTradeInsScreen } from '@/features/tradein/Shop';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopTradeInsScreen businessId={String(id)} />;
}
