'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';

export type Arrival = components['schemas']['ArrivalOut'];
export type ShopArrival = components['schemas']['ShopArrivalOut'];
export type Condition = Arrival['condition'];
export const CONDITIONS: Condition[] = ['new', 'refurbished', 'used'];

/** Days, hours and minutes left, never negative. */
export function timeLeft(releasedAt: string, now: number) {
  const minutes = Math.max(0, Math.ceil((Date.parse(releasedAt) - now) / 60_000));
  return { days: Math.floor(minutes / 1440), hours: Math.floor((minutes % 1440) / 60), minutes: minutes % 60 };
}

/** What the signed-in person saved or is waiting for, and how to change it. */
export function useWatches(lang: string) {
  const auth = useAuthManager();
  const signedIn = useAuthState().status === 'authenticated';
  const qc = useQueryClient();
  const list = useQuery({
    queryKey: ['arrival-watches', lang],
    enabled: signedIn,
    queryFn: async () => unwrap(await auth.client.GET('/v1/me/arrivals/watches', { params: { query: { lang: lang as 'en' } } })),
  });
  const toggle = useMutation({
    mutationFn: async (v: { id: string; kind: 'saved' | 'reminder'; on: boolean }) => {
      const path = v.kind === 'saved' ? '/v1/me/arrivals/{arrival_id}/saved' : '/v1/me/arrivals/{arrival_id}/reminder';
      const options = { params: { path: { arrival_id: v.id } } };
      const r = v.on ? await auth.client.PUT(path, options) : await auth.client.DELETE(path, options);
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['arrival-watches'] }),
  });
  const find = (id: string) => list.data?.items.find((i) => i.id === id);
  return { signedIn, list, toggle, find };
}
