import { unwrap, type ApiClient } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { apiLang } from '@/lib/public-client';
import { useAuthManager } from '@/features/auth/auth-provider';

interface Node { id: string; name: string; kind?: string; children?: Node[] }
export interface CatOption { id: string; name: string; depth: number; leaf: boolean; kind?: string | undefined }

export function flattenCategories(nodes: Node[], depth = 0): CatOption[] {
  return nodes.flatMap((n) => [{ id: n.id, name: n.name, depth, leaf: !(n.children?.length), kind: n.kind }, ...flattenCategories(n.children ?? [], depth + 1)]);
}

export function useCategories() {
  const auth = useAuthManager();
  return useQuery({
    queryKey: ['categories'],
    staleTime: 3_600_000,
    queryFn: async () => flattenCategories(unwrap(await (auth.client as ApiClient).GET('/v1/categories', { params: { query: { lang: apiLang() } } })) as Node[]),
  });
}

export function useDistricts() {
  const auth = useAuthManager();
  return useQuery({
    queryKey: ['districts'],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin-areas', { params: { query: { level: 'district', lang: apiLang() } } })),
  });
}
