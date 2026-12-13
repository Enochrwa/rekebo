import { useLocalSearchParams } from 'expo-router';
import { ShopRequestScreen } from '@/features/requests/ShopScreens';

export default function Screen() {
  const { id, rid } = useLocalSearchParams<{ id: string; rid: string }>();
  return <ShopRequestScreen businessId={id} requestId={rid} />;
}
