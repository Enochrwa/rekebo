import { useLocalSearchParams } from 'expo-router';
import { ShopCommunityScreen } from '@/features/community/ShopCommunityScreen';

export default function ShopCommunity() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopCommunityScreen businessId={String(id)} />;
}
