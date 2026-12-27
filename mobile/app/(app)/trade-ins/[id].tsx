import { useLocalSearchParams } from 'expo-router';
import { TradeInScreen } from '@/features/tradein/Owner';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <TradeInScreen id={String(id)} />;
}
