import { TrackPage } from '@/features/requests/customer-pages';

export const metadata = { robots: { index: false }, referrer: 'no-referrer' };

export default async function Page({ params }: { params: Promise<{ token: string }> }) {
  return <TrackPage token={(await params).token} />;
}
