import { localisedMetadata } from '@/lib/page-metadata';

export const generateMetadata = () => localisedMetadata('/pricing');

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
