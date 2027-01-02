import type { components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import type { Lang } from '@/features/social/FeedScreen';

export type Arrival = components['schemas']['ArrivalOut'];
export type ShopArrival = components['schemas']['ShopArrivalOut'];
export type Condition = Arrival['condition'];
export const CONDITIONS: Condition[] = ['new', 'refurbished', 'used'];

/** Days, hours and minutes left, never negative. */
export function timeLeft(releasedAt: string, now: number) {
  const minutes = Math.max(0, Math.ceil((Date.parse(releasedAt) - now) / 60_000));
  return { days: Math.floor(minutes / 1440), hours: Math.floor((minutes % 1440) / 60), minutes: minutes % 60 };
}

/** What the person saved or is waiting for, and how to change it. */
export function useWatches(lang: Lang) {
  const auth = useAuthManager();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ['arrival-watches', lang], queryFn: () => call(auth.client.GET('/v1/me/arrivals/watches', { params: { query: { lang } } })) });
  const toggle = useMutation({
    mutationFn: (v: { id: string; kind: 'saved' | 'reminder'; on: boolean }) => {
      const path = v.kind === 'saved' ? '/v1/me/arrivals/{arrival_id}/saved' : '/v1/me/arrivals/{arrival_id}/reminder';
      const options = { params: { path: { arrival_id: v.id } } };
      return call<unknown>(v.on ? auth.client.PUT(path, options) : auth.client.DELETE(path, options));
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['arrival-watches'] }),
  });
  const find = (id: string) => list.data?.items.find((i) => i.id === id);
  return { list, toggle, find };
}
