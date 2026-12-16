import { useLocalSearchParams } from 'expo-router';
import { ShopReviewsScreen } from '@/features/tickets/ShopReviewsScreen';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopReviewsScreen businessId={id} />;
}
