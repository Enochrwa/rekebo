'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { card } from '@/features/fleet/common';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { checklistProblem, newItemKey, type Item } from './checklist-rules';

type Checklist = components['schemas']['ChecklistOut'];
const LANGS = ['rw', 'en', 'fr'] as const;

/** Publishing makes a new version; booked jobs keep the version they were booked with. */
function Editor({ list }: { list: Checklist }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [items, setItems] = useState<Item[]>(list.items as unknown as Item[]);
  const change = (index: number, part: Partial<Item>) => setItems((all) => all.map((item, i) => (i === index ? { ...item, ...part } : item)));
  const move = (index: number, by: -1 | 1) => setItems((all) => {
    const next = [...all];
    const [item] = next.splice(index, 1);
    next.splice(index + by, 0, item!);
    return next;
  });
  const publish = useMutation({
    mutationFn: async () => unwrap(await auth.client.PUT('/v1/admin/cheki/checklists/{kind}', { params: { path: { kind: list.kind as 'phone' } }, body: { items } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin', 'cheki', 'checklists'] }),
  });
  const problem = checklistProblem(items);
  return (
    <div className="space-y-2">
      <ol className="space-y-2">
        {items.map((item, index) => (
          <li key={item.key} className={card}>
            {LANGS.map((lang) => (
              <label key={lang} className={fieldLabel}>{t(`cheki.editor.label_${lang}`)}
                <input className={field} maxLength={120} value={item.labels[lang]} onChange={(e) => change(index, { labels: { ...item.labels, [lang]: e.target.value } })} />
              </label>
            ))}
            <Checkbox label={t('cheki.critical')} checked={item.critical} onChange={(e) => change(index, { critical: e.target.checked })} />
            <div className="flex gap-2">
              <Button variant="ghost" disabled={index === 0} onClick={() => move(index, -1)}>{t('cheki.editor.up')}</Button>
              <Button variant="ghost" disabled={index === items.length - 1} onClick={() => move(index, 1)}>{t('cheki.editor.down')}</Button>
              <Button variant="ghost" onClick={() => setItems((all) => all.filter((_, i) => i !== index))}>{t('cheki.editor.remove')}</Button>
            </div>
          </li>
        ))}
      </ol>
      <Button variant="ghost" disabled={items.length >= 40} onClick={() => setItems((all) => [...all, { key: newItemKey(all), labels: { rw: '', en: '', fr: '' }, critical: false }])}>{t('cheki.editor.add')}</Button>
      {problem ? <Alert kind="info">{t(`cheki.editor.problem_${problem}`)}</Alert> : null}
      <Problem error={publish.error} />
      {publish.isSuccess ? <Alert kind="success">{t('cheki.editor.published', { version: publish.data.version })}</Alert> : null}
      <Button loading={publish.isPending} disabled={!!problem} onClick={() => publish.mutate()}>{t('cheki.editor.publish')}</Button>
    </div>
  );
}

export function ChecklistEditor() {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const lists = useQuery({ queryKey: ['admin', 'cheki', 'checklists'], refetchOnWindowFocus: false, queryFn: async () => unwrap(await auth.client.GET('/v1/admin/cheki/checklists')) });
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">{t('cheki.editor.title')}</h2>
      <Problem error={lists.error} />
      {lists.data?.map((list) => (
        <details key={`${list.kind}-${list.version}`} className={card}>
          <summary className="min-h-12 py-3 font-semibold">{t(`cheki.editor.kind_${list.kind}`)} · v{list.version}</summary>
          <Editor list={list} />
        </details>
      ))}
    </section>
  );
}
