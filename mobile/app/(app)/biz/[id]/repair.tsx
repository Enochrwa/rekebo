import { useLocalSearchParams } from 'expo-router';
import { ShopRepairScreen } from '@/features/tickets/ShopRepairScreen';

export default function Screen() {
  const { id, ticketId } = useLocalSearchParams<{ id: string; ticketId: string }>();
  return <ShopRepairScreen businessId={id} ticketId={ticketId} />;
}
