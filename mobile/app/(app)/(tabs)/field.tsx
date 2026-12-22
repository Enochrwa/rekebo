import { AgentHomeScreen } from '@/features/agent/AgentHomeScreen';
import { MfaGate } from '@/features/security/Mfa';

export default function Field() {
  return <MfaGate><AgentHomeScreen /></MfaGate>;
}
