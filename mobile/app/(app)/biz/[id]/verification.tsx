import { useLocalSearchParams } from 'expo-router';
import { VerificationScreen } from '@/features/shop/VerificationScreen';

export default function Route() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <VerificationScreen businessId={String(id)} />;
}
