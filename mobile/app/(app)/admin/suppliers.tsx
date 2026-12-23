import { AdminSuppliersScreen } from '@/features/parts/AdminSuppliers';
import { MfaGate } from '@/features/security/Mfa';

export default function Screen() {
  return <MfaGate><AdminSuppliersScreen /></MfaGate>;
}
