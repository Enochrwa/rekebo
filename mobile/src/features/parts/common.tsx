import type { components } from '@rekebo/api-client';
import { PART_GRADES, type PartGradeCode } from '@rekebo/validators';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { type T } from '@/features/devices/model';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Button, Chip, Muted, TextField, useTheme } from '@/ui';

export type Model = components['schemas']['ModelRefOut'];
type Node = components['schemas']['CategoryOut'];

export const daysSince = (iso: string, now = Date.now()) => Math.max(0, Math.floor((now - new Date(iso).getTime()) / 86_400_000));
export const newKey = () => `m-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;

const flatten = (nodes: Node[]): Node[] => nodes.flatMap((n) => [n, ...flatten(n.children ?? [])]);

function Choices({ title, children }: { title: string; children: React.ReactNode }) {
  const th = useTheme();
  return (
    <View style={{ gap: 6 }}>
      <Text style={{ color: th.text, fontWeight: '600' }}>{title}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>{children}</View>
    </View>
  );
}

export function CategoryChips({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const q = useQuery({
    queryKey: ['categories', locale],
    staleTime: 3_600_000,
    queryFn: () => call(auth.client.GET('/v1/categories', { params: { query: { lang: locale } } })),
  });
  const parts = flatten(q.data ?? []).filter((c) => c.kind === 'part' && !c.children?.length);
  return (
    <Choices title={t('parts.category')}>
      {parts.map((c) => <Chip key={c.id} label={c.name} selected={value === c.id} onPress={() => onChange(value === c.id ? '' : c.id)} testID={`cat-${c.slug}`} />)}
    </Choices>
  );
}

export function GradeChips({ value, onChange }: { value: PartGradeCode | ''; onChange: (g: PartGradeCode | '') => void }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  return (
    <Choices title={t('parts.grade')}>
      {PART_GRADES.map((g) => <Chip key={g} label={tt(`quotes.grades.${g}`)} selected={value === g} onPress={() => onChange(value === g ? '' : g)} testID={`grade-${g}`} />)}
    </Choices>
  );
}

/** Type-ahead over the device catalogue; chosen models can be tapped to remove them. */
export function ModelPicker({ chosen, onChange, max = 20 }: { chosen: Model[]; onChange: (models: Model[]) => void; max?: number }) {
  const { t } = useI18n();
  const tt = t as unknown as T;
  const auth = useAuthManager();
  const [q, setQ] = useState('');
  const term = q.trim();
  const found = useQuery({
    queryKey: ['device-models', 'parts', term],
    enabled: term.length >= 2,
    queryFn: () => call(auth.client.GET('/v1/device-models', { params: { query: { q: term } } })),
  });
  const options = (found.data ?? []).filter((m) => !chosen.some((c) => c.id === m.id)).slice(0, 6);
  const pick = (model: Model) => {
    onChange(max === 1 ? [model] : [...chosen, model]);
    setQ('');
  };
  return (
    <View style={{ gap: 8 }}>
      {chosen.map((m) => <Button key={m.id} variant="secondary" title={`${m.name} ✕`} onPress={() => onChange(chosen.filter((c) => c.id !== m.id))} testID={`chosen-${m.id}`} />)}
      {chosen.length < max ? <TextField label={t('parts.model')} placeholder={t('parts.modelPlaceholder')} value={q} onChangeText={setQ} maxLength={40} autoCorrect={false} testID="model-search" /> : null}
      {term.length >= 2 && found.isSuccess && options.length === 0 ? <Muted>{tt('parts.noModels')}</Muted> : null}
      {term.length >= 2 ? options.map((m) => <Button key={m.id} variant="ghost" title={`${m.brand} ${m.name}`} onPress={() => pick({ id: m.id, name: `${m.brand} ${m.name}` })} testID={`model-${m.id}`} />) : null}
    </View>
  );
}
