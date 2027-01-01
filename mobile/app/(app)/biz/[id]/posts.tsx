import { useLocalSearchParams } from 'expo-router';
import { ShopPostsScreen } from '@/features/social/ShopPostsScreen';

export default function Posts() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ShopPostsScreen businessId={String(id)} />;
}
