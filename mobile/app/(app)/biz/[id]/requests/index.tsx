import { useLocalSearchParams } from 'expo-router';
import { ShopInboxScreen } from '@/features/requests/ShopScreens';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopInboxScreen businessId={id} />;
}
