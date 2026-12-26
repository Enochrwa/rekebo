import { AdminCommissionScreen } from '@/features/commission/Admin';
import { MfaGate } from '@/features/security/Mfa';

export default function Screen() {
  return <MfaGate><AdminCommissionScreen /></MfaGate>;
}
