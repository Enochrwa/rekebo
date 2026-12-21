import { useQuery } from '@tanstack/react-query';
import { useAuthManager, useAuthState } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useFlags } from '@/lib/client-config';

/** Shops that can be worked on from the phone: only those that are live, and only for roles that touch jobs. */
export const canWork = (s: { status: string }): boolean => s.status === 'active';

/** One request for every shop I work in (S10-02): counts for the cards and the tab badge. Polls gently. */
export function useShopMode() {
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const { shopMode } = useFlags();
  return useQuery({
    queryKey: ['shop-mode'],
    enabled: signedIn && shopMode,
    queryFn: () => call(auth.client.GET('/v1/me/shop-mode')),
    refetchInterval: 60_000,
    staleTime: 20_000,
  });
}

/** Number on the "My shops" tab: things waiting for a person. Zero hides the badge. */
export function useShopBadge(): number {
  return useShopMode().data?.totals.needs_attention ?? 0;
}
