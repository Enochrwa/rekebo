import { useLocalSearchParams } from 'expo-router';
import { MfaGate } from '@/features/security/Mfa';
import { TemplateFlowScreen } from '@/features/shop/TemplateFlowScreen';

export default function Route() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <MfaGate><TemplateFlowScreen businessId={String(id)} agent /></MfaGate>;
}
