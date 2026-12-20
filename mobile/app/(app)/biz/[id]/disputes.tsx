import { useLocalSearchParams } from 'expo-router';
import { ShopDisputesScreen } from '@/features/disputes/DisputeScreens';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopDisputesScreen businessId={String(id)} />;
}
