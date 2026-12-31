import { LegalPage } from '@/features/legal/legal-page';
import { localisedMetadata } from '@/lib/page-metadata';

export const generateMetadata = () => localisedMetadata('/legal/terms');

export default function Page() {
  return <LegalPage doc="terms" />;
}
