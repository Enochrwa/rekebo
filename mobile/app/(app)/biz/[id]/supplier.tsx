import { useLocalSearchParams } from 'expo-router';
import { SupplierScreen } from '@/features/parts/Supplier';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <SupplierScreen businessId={String(id)} />;
}
