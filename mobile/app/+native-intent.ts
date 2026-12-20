import { rewriteIncoming } from '@/lib/deeplink';

/** Called by Expo Router for every link that launches or foregrounds the app. */
export function redirectSystemPath({ path }: { path: string; initial: boolean }): string {
  try {
    return rewriteIncoming(path);
  } catch {
    return '/';
  }
}
