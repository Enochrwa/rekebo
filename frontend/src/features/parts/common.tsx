'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { PART_GRADES, type PartGradeCode } from '@rekebo/validators';
import { useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';

export type Model = components['schemas']['ModelRefOut'];
type Node = components['schemas']['CategoryOut'];

export const input = 'mt-1 min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3';
export const label = 'block text-sm font-medium';

export function Problem({ error }: { error: unknown }) {
  const tr = useTranslations();
  return error ? <Alert kind="error">{tr(problemRef(error).key as never)}</Alert> : null;
}

/** How long ago a listing was confirmed: the fact a technician decides on. */
export function Confirmed({ at }: { at: string }) {
  const tt = useTranslations('parts');
  const [now] = useState(() => Date.now());
  const days = Math.max(0, Math.floor((now - new Date(at).getTime()) / 86_400_000));
  return <>{days === 0 ? tt('confirmedToday') : tt('confirmedAgo', { days })}</>;
}

const flatten = (nodes: Node[]): Node[] => nodes.flatMap((n) => [n, ...flatten(n.children ?? [])]);

export function usePartCategories(): Node[] {
  const auth = useAuthManager();
  const lang = useLocale();
  const q = useQuery({
    queryKey: ['categories', lang],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await auth.client.GET('/v1/categories', { params: { query: { lang: lang as 'en' } } })),
  });
  // The group itself ("Spare parts") is not a part type.
  return flatten(q.data ?? []).filter((c) => c.kind === 'part' && !c.children?.length);
}

export function CategorySelect({ value, onChange, any }: { value: string; onChange: (id: string) => void; any?: boolean }) {
  const tt = useTranslations('parts');
  const categories = usePartCategories();
  return (
    <label className={label}>{tt('category')}
      <select className={input} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{any ? tt('anyCategory') : '—'}</option>
        {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select>
    </label>
  );
}

export function GradeSelect({ value, onChange, any }: { value: PartGradeCode | ''; onChange: (g: PartGradeCode | '') => void; any?: boolean }) {
  const tt = useTranslations('parts');
  const tq = useTranslations('quotes');
  return (
    <label className={label}>{tt('grade')}
      <select className={input} value={value} onChange={(e) => onChange(e.target.value as PartGradeCode | '')}>
        {any ? <option value="">{tt('gradeAny')}</option> : null}
        {PART_GRADES.map((g) => <option key={g} value={g}>{tq(`grades.${g}`)}</option>)}
      </select>
    </label>
  );
}

/** Type-ahead over the device catalogue; chosen models show as removable chips. */
export function ModelPicker({ chosen, onChange, max = 20 }: { chosen: Model[]; onChange: (models: Model[]) => void; max?: number }) {
  const tt = useTranslations('parts');
  const auth = useAuthManager();
  const [q, setQ] = useState('');
  const term = q.trim();
  const found = useQuery({
    queryKey: ['device-models', 'parts', term],
    enabled: term.length >= 2,
    queryFn: async () => unwrap(await auth.client.GET('/v1/device-models', { params: { query: { q: term } } })),
  });
  const options = (found.data ?? []).filter((m) => !chosen.some((c) => c.id === m.id)).slice(0, 8);
  const full = chosen.length >= max;
  return (
    <div className="space-y-2">
      {chosen.length ? (
        <ul className="flex flex-wrap gap-2">
          {chosen.map((m) => (
            <li key={m.id}>
              <button type="button" aria-label={tt('remove', { name: m.name })} className="min-h-12 rounded-full bg-teal-50 px-3 text-sm text-teal-900" onClick={() => onChange(chosen.filter((c) => c.id !== m.id))}>{m.name} ✕</button>
            </li>
          ))}
        </ul>
      ) : null}
      {full ? null : (
        <label className={label}>{tt('model')}
          <input className={input} value={q} maxLength={40} autoComplete="off" placeholder={tt('modelPlaceholder')} onChange={(e) => setQ(e.target.value)} />
        </label>
      )}
      {term.length >= 2 && found.isSuccess && options.length === 0 ? <p className="text-sm text-gray-600">{tt('noModels')}</p> : null}
      {term.length >= 2 && options.length ? (
        <ul className="divide-y rounded-lg border border-gray-200">
          {options.map((m) => (
            <li key={m.id}>
              <button type="button" className="min-h-12 w-full px-3 text-left text-sm" onClick={() => { onChange(max === 1 ? [{ id: m.id, name: `${m.brand} ${m.name}` }] : [...chosen, { id: m.id, name: `${m.brand} ${m.name}` }]); setQ(''); }}>{m.brand} {m.name}</button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
