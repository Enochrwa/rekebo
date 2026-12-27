import { useLocalSearchParams } from 'expo-router';
import { SellScreen } from '@/features/market/Sell';

export default function Screen() {
  const { id, device } = useLocalSearchParams<{ id: string; device?: string }>();
  return <SellScreen businessId={String(id)} {...(device ? { device: String(device) } : {})} />;
}
