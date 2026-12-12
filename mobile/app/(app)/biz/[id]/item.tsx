import { useLocalSearchParams } from 'expo-router';
import { ItemFormScreen } from '@/features/shop/ItemFormScreen';

export default function Route() {
  const { id, itemId } = useLocalSearchParams<{ id: string; itemId?: string }>();
  return <ItemFormScreen businessId={String(id)} {...(itemId ? { itemId: String(itemId) } : {})} />;
}
