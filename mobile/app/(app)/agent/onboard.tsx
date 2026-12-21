import { OnboardScreen } from '@/features/agent/OnboardScreen';
import { MfaGate } from '@/features/security/Mfa';

export default function Route() {
  return <MfaGate><OnboardScreen /></MfaGate>;
}
