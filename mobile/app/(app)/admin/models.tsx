import { CurationScreen } from '@/features/care/Curation';
import { MfaGate } from '@/features/security/Mfa';

export default function Models() {
  return <MfaGate><CurationScreen /></MfaGate>;
}
