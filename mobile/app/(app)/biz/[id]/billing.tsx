import { useLocalSearchParams } from 'expo-router';
import { BillingScreen } from '@/features/billing/Billing';

export default function Screen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <BillingScreen businessId={String(id)} />;
}
