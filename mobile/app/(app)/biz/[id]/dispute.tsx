import { useLocalSearchParams } from 'expo-router';
import { ShopDisputeScreen } from '@/features/disputes/DisputeScreens';

export default function Screen() {
  const { id, did } = useLocalSearchParams<{ id: string; did: string }>();
  return <ShopDisputeScreen businessId={String(id)} id={String(did)} />;
}
