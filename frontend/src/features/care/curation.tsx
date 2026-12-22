'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { emptyForm, toBody, toForm, type ProfileForm } from '@rekebo/validators';

type Model = components['schemas']['CuratedModelOut'];

const area = 'min-h-24 w-full rounded-lg border border-gray-300 px-3 py-2 text-base';
const select = 'min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3 text-base';

type CategoryNode = { id: string; name: string; kind: string; children?: CategoryNode[] };

const deviceKinds = (nodes: CategoryNode[]): CategoryNode[] =>
  nodes.flatMap((n) => [...(n.kind === 'device' && !n.children?.length ? [n] : []), ...deviceKinds(n.children ?? [])]);

function useProblem(...errors: unknown[]) {
  const t = useTranslations();
  const e = errors.find(Boolean);
  return e ? <Alert kind="error">{t(problemRef(e).key as never)}</Alert> : null;
}

/** S12-01: every model, with its page when there is one. */
export function ModelCuration() {
  const t = useTranslations();
  const auth = useAuthManager();
  const [q, setQ] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ['admin', 'models', q],
    queryFn: async () => unwrap(await auth.client.GET('/v1/admin/device-models', { params: { query: q ? { q } : {} } })),
  });
  const problem = useProblem(list.error);
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">{t('care.admin.title')}</h1>
      <p className="text-sm text-gray-600">{t('care.admin.intro')}</p>
      <Field label={t('care.admin.search')} value={q} maxLength={40} onChange={(e) => setQ(e.target.value)} />
      {problem}
      <ul className="space-y-2">
        {list.data?.map((m) => (
          <li key={m.model_id} className="rounded-lg border border-gray-200 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>
                <span className="font-semibold">{m.brand} {m.name}</span>
                <span className="block text-sm text-gray-600">{m.category} · {t(`care.admin.status.${m.status}`)}</span>
              </span>
              <Button variant="ghost" onClick={() => setOpen(open === m.model_id ? null : m.model_id)} aria-expanded={open === m.model_id}>{t('care.admin.edit')}</Button>
            </div>
            {open === m.model_id ? <Editor model={m} onSaved={() => setOpen(null)} /> : null}
          </li>
        ))}
      </ul>
      <AddModel />
    </div>
  );
}

function Editor({ model, onSaved }: { model: Model; onSaved: () => void }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [f, setF] = useState<ProfileForm>(() => (model.profile ? toForm(model.profile) : emptyForm()));
  const set = (p: Partial<ProfileForm>) => setF((x) => ({ ...x, ...p }));
  const save = useMutation({
    mutationFn: async (status: 'draft' | 'published') =>
      unwrap(await auth.client.PUT('/v1/admin/device-models/{model_id}/profile', { params: { path: { model_id: model.model_id } }, body: toBody(f, status) })),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['admin', 'models'] }); onSaved(); },
  });
  const problem = useProblem(save.error);
  const lines = [['strengths', 'care.admin.strengths'], ['limits', 'care.admin.limits'], ['common_issues', 'care.admin.issues'], ['care_tips', 'care.admin.care']] as const;
  return (
    <div className="mt-3 space-y-3">
      <label className="block text-sm font-medium">
        {t('care.admin.truth')}
        <select className={select} value={f.truth_label} onChange={(e) => set({ truth_label: e.target.value as ProfileForm['truth_label'] })}>
          {(['estimated', 'reported', 'manufacturer'] as const).map((k) => <option key={k} value={k}>{t(`truth.${k}`)}</option>)}
        </select>
      </label>
      <Field label={t('care.admin.source')} value={f.source_note} maxLength={200} onChange={(e) => set({ source_note: e.target.value })} />
      <Field label={t('care.admin.year')} type="number" value={f.release_year} onChange={(e) => set({ release_year: e.target.value })} />
      <Field label={t('care.admin.support')} type="date" value={f.support_until} onChange={(e) => set({ support_until: e.target.value })} />
      <label className="block text-sm font-medium">{t('care.admin.specs')}<textarea className={area} value={f.specs} onChange={(e) => set({ specs: e.target.value })} /></label>
      <p className="text-xs text-gray-600">{t('care.admin.lines')}</p>
      {lines.map(([key, label]) => (
        <label key={key} className="block text-sm font-medium">{t(label)}<textarea className={area} value={f[key]} onChange={(e) => set({ [key]: e.target.value })} /></label>
      ))}
      {problem}
      <div className="flex gap-2">
        <Button variant="secondary" loading={save.isPending} onClick={() => save.mutate('draft')}>{t('care.admin.saveDraft')}</Button>
        <Button loading={save.isPending} onClick={() => save.mutate('published')}>{t('care.admin.publish')}</Button>
      </div>
    </div>
  );
}

function AddModel() {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [category, setCategory] = useState('');
  const [brand, setBrand] = useState('');
  const [name, setName] = useState('');
  const kinds = useQuery({
    queryKey: ['categories', 'device'],
    queryFn: async () => unwrap(await auth.client.GET('/v1/categories', { params: { query: { lang: apiLang() } } })),
  });
  const add = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/admin/device-models', { body: { category_id: category, brand, name } })),
    onSuccess: () => { setBrand(''); setName(''); return qc.invalidateQueries({ queryKey: ['admin', 'models'] }); },
  });
  const problem = useProblem(add.error);
  return (
    <form className="space-y-3 rounded-lg border border-gray-200 p-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
      <h2 className="font-semibold">{t('care.admin.add')}</h2>
      <label className="block text-sm font-medium">
        {t('care.admin.category')}
        <select className={select} value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">—</option>
          {deviceKinds(kinds.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </label>
      <Field label={t('care.admin.brand')} value={brand} maxLength={40} onChange={(e) => setBrand(e.target.value)} />
      <Field label={t('care.admin.model')} value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
      {problem}
      <Button type="submit" variant="secondary" disabled={!category || !brand.trim() || !name.trim()} loading={add.isPending}>{t('care.admin.add')}</Button>
    </form>
  );
}
