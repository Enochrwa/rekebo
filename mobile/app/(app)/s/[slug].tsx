import { useLocalSearchParams } from 'expo-router';
import { ShopDetailScreen } from '@/features/find/ShopDetailScreen';

export default function ShopDetail() {
  const { slug } = useLocalSearchParams<{ slug: string }>();
  return <ShopDetailScreen slug={String(slug)} />;
}
