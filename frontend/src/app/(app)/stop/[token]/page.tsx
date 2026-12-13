import { StopMessages } from '@/features/notifications/stop';

export const metadata = { robots: { index: false }, referrer: 'no-referrer' };

export default async function Page({ params }: { params: Promise<{ token: string }> }) {
  return <StopMessages token={(await params).token} />;
}
