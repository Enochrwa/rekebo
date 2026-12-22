import { useLocalSearchParams } from 'expo-router';
import { MfaGate } from '@/features/security/Mfa';
import { AgentShopScreen } from '@/features/agent/AgentShopScreen';

export default function Route() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <MfaGate><AgentShopScreen businessId={String(id)} /></MfaGate>;
}
