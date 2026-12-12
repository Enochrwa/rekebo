import { useLocalSearchParams } from 'expo-router';
import { CatalogueScreen } from '@/features/shop/CatalogueScreen';

export default function Route() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <CatalogueScreen businessId={String(id)} />;
}
