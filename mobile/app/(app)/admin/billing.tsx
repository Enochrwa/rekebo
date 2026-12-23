import { AdminPaymentsScreen } from '@/features/billing/AdminPayments';
import { MfaGate } from '@/features/security/Mfa';

export default function Screen() {
  return <MfaGate><AdminPaymentsScreen /></MfaGate>;
}
