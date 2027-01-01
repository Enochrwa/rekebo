'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useAuthManager } from '@/features/auth/auth-provider';

export type Post = components['schemas']['PostOut'];
export type FeedItem = components['schemas']['FeedItemOut'];
export type Follow = components['schemas']['FollowOut'];
export type FollowKind = Follow['kind'];
export type T = (key: string, values?: Record<string, string | number>) => string;

export const day = (iso: string) => iso.slice(0, 10);

/** The feature is switched on by the server; entry points stay hidden until it says so. */
export function useSocialEnabled(): boolean {
  const auth = useAuthManager();
  const config = useQuery({
    queryKey: ['client-config'],
    staleTime: 600_000,
    retry: false,
    queryFn: async () => unwrap(await auth.client.GET('/v1/meta/client-config')),
  });
  return config.data?.flags?.['feed'] === true;
}
