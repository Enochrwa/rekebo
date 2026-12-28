import { useLocalSearchParams } from 'expo-router';
import { ShopFleetRequestScreen } from '@/features/fleet/Shop';

export default function Screen() {
  const { id, rid } = useLocalSearchParams<{ id: string; rid: string }>();
  return <ShopFleetRequestScreen businessId={String(id)} requestId={String(rid)} />;
}
