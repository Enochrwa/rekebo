import { useQuery } from '@tanstack/react-query';
import type { components } from '@rekebo/api-client';
import { useAuthManager } from '@/auth/auth-provider';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';

type Lang = 'rw' | 'en' | 'fr';
const DAY = 24 * 3600 * 1000;

export function useDistricts() {
  const auth = useAuthManager();
  const { locale } = useI18n();
  return useQuery({
    queryKey: ['districts', locale],
    staleTime: DAY,
    gcTime: 7 * DAY,
    queryFn: () => call(auth.client.GET('/v1/admin-areas', { params: { query: { level: 'district', lang: locale as Lang } } })),
  });
}

export type CategoryNode = components['schemas']['CategoryOut'];

export function useCategories() {
  const auth = useAuthManager();
  const { locale } = useI18n();
  return useQuery({
    queryKey: ['categories', locale],
    staleTime: DAY,
    gcTime: 7 * DAY,
    queryFn: () => call(auth.client.GET('/v1/categories', { params: { query: { lang: locale as Lang } } })),
  });
}

/** Leaves first-class for pickers: a group with children is replaced by its children. */
export function leafCategories(tree: CategoryNode[] | undefined): CategoryNode[] {
  return (tree ?? []).flatMap((n) => (n.children && n.children.length ? leafCategories(n.children) : [n]));
}
