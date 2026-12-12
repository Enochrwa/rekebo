import { useLocalSearchParams } from 'expo-router';
import { AgentShopScreen } from '@/features/agent/AgentShopScreen';

export default function Route() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <AgentShopScreen businessId={String(id)} />;
}
