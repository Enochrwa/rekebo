'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useRef, type ReactNode } from 'react';
import { Alert } from '@/components/ui/alert';
import { useAuthManager } from '@/features/auth/auth-provider';
import { type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { publicClient } from '@/lib/public-client';

export type Organisation = components['schemas']['OrganisationOut'];
export type FleetDevice = components['schemas']['FleetDeviceOut'];
export type GroupRequest = components['schemas']['GroupRequestOut'];
export type Department = components['schemas']['DepartmentOut'];
type Node = components['schemas']['CategoryOut'];

export const card = 'space-y-2 rounded-lg border border-gray-200 p-3';
export const page = 'mx-auto max-w-2xl space-y-4 p-4 pb-16';
export const chip = 'min-h-12 shrink-0 rounded-lg px-3 py-3 text-sm font-medium';
export const day = (iso: string) => iso.slice(0, 10);
export const canWrite = (org: Organisation | undefined) => !!org && org.status === 'active' && org.my_role !== 'viewer';
export const deviceName = (d: { brand: string | null; model_name: string | null; category_name: string }) =>
  [d.brand, d.model_name].filter(Boolean).join(' ') || d.category_name;

/** One key per distinct thing sent, so a retry after a dropped connection is not a second one. */
export function useIntentKey() {
  const intent = useRef({ for: '', key: '' });
  const keyFor = (what: unknown) => {
    const text = JSON.stringify(what);
    if (intent.current.for !== text) intent.current = { for: text, key: crypto.randomUUID() };
    return intent.current.key;
  };
  keyFor.done = () => { intent.current = { for: '', key: '' }; };
  return keyFor;
}

export function useOrganisation(id: string) {
  const auth = useAuthManager();
  const lang = useLocale() as 'en';
  return useQuery({
    queryKey: ['fleet', id, 'org', lang],
    queryFn: async () => unwrap(await auth.client.GET('/v1/organizations/{organization_id}', { params: { path: { organization_id: id }, query: { lang } } })),
  });
}

export function useDepartments(id: string) {
  const auth = useAuthManager();
  return useQuery({
    queryKey: ['fleet', id, 'departments'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/organizations/{organization_id}/departments', { params: { path: { organization_id: id } } })),
  });
}

export function useDistricts() {
  const lang = useLocale() as 'en';
  return useQuery({
    queryKey: ['districts', lang],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await publicClient().GET('/v1/admin-areas', { params: { query: { level: 'district', lang } } })),
  });
}

const flatten = (nodes: Node[]): Node[] => nodes.flatMap((n) => [n, ...flatten(n.children ?? [])]);

export function useDeviceKinds(): Node[] {
  const auth = useAuthManager();
  const lang = useLocale() as 'en';
  const q = useQuery({
    queryKey: ['categories', lang],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/categories', { params: { query: { lang } } })),
  });
  return flatten(q.data ?? []).filter((c) => c.kind === 'device');
}

/** Saves text as a file from the browser; nothing is uploaded anywhere. */
export function download(filename: string, text: string) {
  const url = URL.createObjectURL(new Blob(['\ufeff', text], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

const TABS = [['devices', ''], ['import', '/import'], ['requests', '/requests'], ['report', '/report'], ['people', '/people']] as const;

export function OrgShell({ id, tab, children }: { id: string; tab: (typeof TABS)[number][0]; children: (org: Organisation) => ReactNode }) {
  const t = useTranslations() as unknown as T;
  const org = useOrganisation(id);
  return (
    <main className={page}>
      <Link href="/fleet" className="text-sm text-teal-700 underline">{t('fleet.title')}</Link>
      <Problem error={org.error} />
      {org.data ? (
        <>
          <h1 className="text-2xl font-bold">{org.data.name}</h1>
          <p className="text-sm text-gray-600">{t(`fleet.kinds.${org.data.kind}`)}{org.data.district_name ? `, ${org.data.district_name}` : ''} · {t(org.data.verified ? 'fleet.verified' : 'fleet.unverified')}</p>
          {org.data.status === 'closed' ? <Alert kind="info">{t('fleet.closed')}</Alert> : null}
          <nav className="flex gap-1 overflow-x-auto" aria-label={org.data.name}>
            {TABS.filter(([key]) => key !== 'import' || canWrite(org.data)).map(([key, path]) => (
              <Link key={key} href={`/fleet/${id}${path}`} aria-current={tab === key ? 'page' : undefined} className={`${chip} ${tab === key ? 'bg-teal-600 text-white' : 'bg-gray-100'}`}>{t(`fleet.tabs.${key}`)}</Link>
            ))}
          </nav>
          {children(org.data)}
        </>
      ) : null}
    </main>
  );
}
