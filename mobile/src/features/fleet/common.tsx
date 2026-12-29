import type { components } from '@rekebo/api-client';
import { useQuery } from '@tanstack/react-query';
import { useRef, type ReactNode } from 'react';
import { ScrollView, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { newKey } from '@/features/parts/common';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Chip, Muted, useTheme } from '@/ui';

export type Organisation = components['schemas']['OrganisationOut'];
export type FleetDevice = components['schemas']['FleetDeviceOut'];
export type GroupRequest = components['schemas']['GroupRequestOut'];
export type Department = components['schemas']['DepartmentOut'];
type Node = components['schemas']['CategoryOut'];

export const day = (iso: string) => iso.slice(0, 10);
export const digits = (v: string) => v.replace(/\D/g, '');
export const canWrite = (org: Organisation) => org.status === 'active' && org.my_role !== 'viewer';
export const deviceName = (d: { brand: string | null; model_name: string | null; category_name: string }) =>
  [d.brand, d.model_name].filter(Boolean).join(' ') || d.category_name;

export function useFleet() {
  const { t, locale } = useI18n();
  return { t: t as unknown as T, lang: locale as 'en', auth: useAuthManager(), th: useTheme() };
}

/** One key per distinct thing sent, so a retry on a bad connection is not a second one. */
export function useIntentKey() {
  const intent = useRef({ for: '', key: '' });
  const keyFor = (what: unknown) => {
    const text = JSON.stringify(what);
    if (intent.current.for !== text) intent.current = { for: text, key: newKey() };
    return intent.current.key;
  };
  keyFor.done = () => { intent.current = { for: '', key: '' }; };
  return keyFor;
}

export function Screen({ children }: { children: ReactNode }) {
  const th = useTheme();
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 64 }} keyboardShouldPersistTaps="handled">
      {children}
    </ScrollView>
  );
}

export function Choice<V extends string>({ label, options, value, onChange, testID }: { label: string; options: readonly { value: V; label: string }[]; value: V | ''; onChange: (v: V) => void; testID?: string }) {
  return (
    <View style={{ gap: 6 }}>
      <Muted>{label}</Muted>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }} accessibilityRole="radiogroup">
        {options.map((o) => <Chip key={o.value} label={o.label} selected={value === o.value} testID={testID ? `${testID}-${o.value}` : undefined} onPress={() => onChange(o.value)} />)}
      </View>
    </View>
  );
}

export function useDistricts() {
  const { auth, lang } = useFleet();
  return useQuery({ queryKey: ['districts', lang], queryFn: () => call(auth.client.GET('/v1/admin-areas', { params: { query: { level: 'district', lang } } })) });
}

export function useDepartments(id: string) {
  const { auth } = useFleet();
  return useQuery({ queryKey: ['fleet', id, 'departments'], queryFn: () => call(auth.client.GET('/v1/organizations/{organization_id}/departments', { params: { path: { organization_id: id } } })) });
}

const flatten = (nodes: Node[]): Node[] => nodes.flatMap((n) => [n, ...flatten(n.children ?? [])]);

export function useDeviceKinds(): Node[] {
  const { auth, lang } = useFleet();
  const q = useQuery({ queryKey: ['categories', lang], queryFn: () => call(auth.client.GET('/v1/categories', { params: { query: { lang } } })) });
  return flatten(q.data ?? []).filter((c) => c.kind === 'device');
}
